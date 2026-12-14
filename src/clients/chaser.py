"""Lambda: the confirmation chaser (plan job 14).

The salon's payment policy is card confirmation, so a new appointment stays
"unconfirmed" until the client confirms it with a card in Fresha. Twice a
day, at 09:00 and 17:00 London, this looks at the mirrored client list for
unconfirmed appointments that have come within 72 hours, checks each one
live in Fresha (a client may have confirmed since the mirror ran), and
sends the client one text. One nudge per appointment, ever, remembered on
the client's row: whoever was texted at 09:00 is not texted at 17:00 or
the next day. A client with two appointments due gets one text for both.

Texts only go between 09:00 and 17:15 London (user, 2026-12-02: "texts
should only be sent between 9am - 5pm"); a run outside that is a dry run.

    {}                          chase (texts only go when CHASER_SEND_TEXTS is true)
    {"dry_run": true}           list who would be chased, send nothing
    {"date": "2026-10-30"}      chase every unconfirmed appointment on that day instead

Environment: CLIENTS_TABLE, FRESHA_SESSION_PARAM, OPS_TOPIC_ARN,
SMS_SENDER_ID, CHASER_SEND_TEXTS, CHASER_FRESHA_REMINDER (true also
presses Fresha's own "Send reminder", which re-sends its confirmation
email), CHASER_TEXT (the wording; may use {first}, {service}, {person},
{when}, {subject}), CHASER_EMAIL_SUBJECT (what {subject} becomes).
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import time
import zoneinfo
from functools import lru_cache

from bot import fresha, fresha_session

from .store import ClientStore

log = logging.getLogger()
log.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

SALON_TZ = zoneinfo.ZoneInfo(os.environ.get("SALON_TIMEZONE", "Europe/London"))
LEAD_HOURS = 72   # an appointment is due its nudge once it starts within this many hours
WINDOW_HOURS = 24  # ...and no nearer than LEAD_HOURS - WINDOW_HOURS: one booked for tomorrow is not told "in 3 days"
SEND_FROM, SEND_UNTIL = dt.time(9, 0), dt.time(17, 15)  # London; the 17:00 run needs a little room
UNCONFIRMED = "UNCONFIRMED"  # Fresha's status for "booked, card confirmation still requested"
DEFAULT_SUBJECT = "Please confirm your appointment"
DEFAULT_TEXT = ("Hi! We're looking forward to seeing you in 3 days! Just a little reminder to confirm your appointment "
                "via Fresha. Simply search your emails for “The Looking Glass Beauty”. Thank you! x – TLG Beauty")
PROJECTION = ("client_id", "name", "first_name", "mobile", "upcoming", "chased", "in_fresha", "blocked")


def lambda_handler(event: dict, context=None) -> dict:
    event = event or {}
    session = fresha_session.get()
    if session is None:
        _ops("Confirmation chaser: no Fresha session",
             "Nobody was chased: the Fresha session parameter is unset or expired. Run scripts/fresha_session.py.")
        return {"error": "no Fresha session"}
    send = os.environ.get("CHASER_SEND_TEXTS", "false").lower() == "true"
    in_hours = sending_hours(dt.datetime.now(SALON_TZ))
    dry_run = bool(event.get("dry_run")) or not send or not in_hours
    try:
        out = run(fresha.Fresha(session), ClientStore(), dry_run=dry_run, target_date=event.get("date"),
                  send_fresha_reminder=os.environ.get("CHASER_FRESHA_REMINDER", "false").lower() == "true",
                  sender_id=os.environ.get("SMS_SENDER_ID", ""), texts_enabled=send)
        out["in_hours"] = in_hours
    except fresha.SessionRejected as exc:
        _ops("Confirmation chaser: Fresha rejected the session", f"{exc}\nRun scripts/fresha_session.py.")
        return {"error": str(exc)}
    if out["candidates"]:
        _ops(f"Confirmation chaser: {out['chased'] if not dry_run else out['would_chase']} of {out['candidates']} "
             f"unconfirmed, {out['date']}" + (" (dry run)" if dry_run else ""), _report(out))
    return out


def run(f: fresha.Fresha, store: ClientStore, *, sms=None, now: dt.datetime | None = None, dry_run: bool = True,
        target_date: str | None = None, send_fresha_reminder: bool = False, sender_id: str = "", texts_enabled: bool = True) -> dict:
    now = now or dt.datetime.now(SALON_TZ)
    stamp = int(now.timestamp())
    latest = now + dt.timedelta(hours=LEAD_HOURS)
    earliest = latest - dt.timedelta(hours=WINDOW_HOURS)
    label_for_run = f"on {target_date}" if target_date else f"starting by {_when(latest.isoformat())}"
    lines: list[str] = []
    counts = {"date": label_for_run, "candidates": 0, "already_chased": 0, "no_mobile": 0, "confirmed_meanwhile": 0,
              "would_chase": 0, "chased": 0, "failed": 0, "dry_run": dry_run, "texts_enabled": texts_enabled}

    def due(appt: dict) -> bool:
        if appt.get("status") != UNCONFIRMED:
            return False
        if target_date:
            return str(appt.get("start") or "")[:10] == target_date
        start = _start(appt.get("start"))
        return start is not None and earliest < start <= latest

    for row in store.all_rows(projection=PROJECTION):
        if not row.get("in_fresha", True) or row.get("blocked"):
            continue
        who = row.get("first_name") or (row.get("name") or "").split(" ")[0] or "there"
        done = {str(c.get("appointment_id")) for c in (row.get("chased") or [])}
        to_text: list[tuple[dict, str]] = []  # this client's appointments still unconfirmed in Fresha right now
        for appt in row.get("upcoming") or []:
            if not due(appt):
                continue
            counts["candidates"] += 1
            appt_id = str(appt.get("id") or "")
            label = f"{row.get('name') or who}: {_services(appt)} {_when(appt.get('start'))}"
            if appt_id in done:
                counts["already_chased"] += 1
                lines.append(f"  already chased: {label}")
                continue
            if not row.get("mobile"):
                counts["no_mobile"] += 1
                lines.append(f"  no mobile, ring them: {label}")
                continue
            try:
                live = f.view(appt_id)
            except fresha.SessionRejected:
                raise
            except fresha.FreshaError as exc:
                counts["failed"] += 1
                lines.append(f"  could not check Fresha: {label} ({exc})")
                continue
            if str(live.get("status") or "").upper() != UNCONFIRMED:
                counts["confirmed_meanwhile"] += 1
                lines.append(f"  now {str(live.get('status') or '?').lower()}: {label}")
                continue
            to_text.append((appt, label))
        if not to_text:
            continue
        # One text per person, whatever the number of appointments it covers.
        if dry_run:
            counts["would_chase"] += len(to_text)
            lines += [f"  would text: {label}" for _, label in to_text]
            continue
        try:
            if send_fresha_reminder:
                for appt, _ in to_text:
                    f.send_protection_reminder(str(appt.get("id") or ""))
            (sms or _sms()).send_text_message(**_sms_kwargs(row["mobile"], message(who, to_text[0][0]), sender_id))
        except Exception as exc:  # noqa: BLE001 - one client's text must not stop the others
            counts["failed"] += len(to_text)
            log.error("Chase failed for client %s: %s", row.get("client_id"), exc)
            lines += [f"  failed: {label}" for _, label in to_text]
            continue
        for appt, label in to_text:
            store.mark_chased(row["client_id"], str(appt.get("id") or ""), now=stamp)
            counts["chased"] += 1
            lines.append(f"  texted: {label}")
    counts["lines"] = lines
    log.info("CONFIRMATION CHASER %s", json.dumps({k: v for k, v in counts.items() if k != "lines"}))
    return counts


def message(first: str, appt: dict) -> str:
    template = os.environ.get("CHASER_TEXT") or DEFAULT_TEXT
    services = appt.get("services") or [{}]
    return template.format(
        first=first, service=_services(appt), person=(services[0].get("with") or "us").split(" ")[0],
        when=_when(appt.get("start")), subject=os.environ.get("CHASER_EMAIL_SUBJECT") or DEFAULT_SUBJECT,
    )


def sending_hours(now: dt.datetime) -> bool:
    return SEND_FROM <= now.astimezone(SALON_TZ).time() <= SEND_UNTIL


def _start(start) -> dt.datetime | None:
    """"2026-10-30T14:00:00[Europe/London]" -> that moment, in salon time."""
    try:
        return dt.datetime.fromisoformat(str(start or "")[:19]).replace(tzinfo=SALON_TZ)
    except ValueError:
        return None


def _services(appt: dict) -> str:
    names = [str(s.get("name") or "").strip() for s in (appt.get("services") or []) if s.get("name")]
    return " and ".join(dict.fromkeys(names)) or "your appointment"


def _when(start) -> str:
    """"2026-10-30T14:00:00[Europe/London]" -> "Thu 30 Oct at 2pm"."""
    raw = str(start or "")[:16]
    try:
        d = dt.datetime.fromisoformat(raw)
    except ValueError:
        return raw
    suffix = "am" if d.hour < 12 else "pm"
    hour = d.hour % 12 or 12
    clock = f"{hour}.{d.minute:02d}{suffix}" if d.minute else f"{hour}{suffix}"
    return f"{d:%a} {d.day} {d:%b} at {clock}"


def _sms_kwargs(number: str, text: str, sender_id: str) -> dict:
    kwargs = {"DestinationPhoneNumber": number, "MessageBody": text, "MessageType": "TRANSACTIONAL"}
    if sender_id:
        kwargs["OriginationIdentity"] = sender_id
    return kwargs


def _report(out: dict) -> str:
    head = [f"Unconfirmed appointments {out['date']}: {out['candidates']}",
            f"Texted: {out['chased']}" if not out["dry_run"] else f"Would text: {out['would_chase']}",
            f"Confirmed since the mirror ran: {out['confirmed_meanwhile']}",
            f"No mobile on file: {out['no_mobile']}", f"Already chased: {out['already_chased']}", f"Failed: {out['failed']}"]
    if not out["texts_enabled"]:
        head.append("Texts are switched off (CHASER_SEND_TEXTS): nothing was sent.")
    elif not out.get("in_hours", True):
        head.append("Outside 09:00 to 17:15: nothing was sent.")
    return "\n".join(head + [""] + out.get("lines", []))


def _ops(subject: str, body: str) -> None:
    topic = os.environ.get("OPS_TOPIC_ARN")
    log.info("%s", subject)
    if not topic:
        return
    try:
        _sns().publish(TopicArn=topic, Subject=f"[TLG] {subject}"[:100], Message=body)
    except Exception:  # noqa: BLE001
        log.exception("Ops email failed")


@lru_cache(maxsize=1)
def _sns():
    import boto3

    return boto3.client("sns")


@lru_cache(maxsize=1)
def _sms():
    import boto3

    return boto3.client("pinpoint-sms-voice-v2")
