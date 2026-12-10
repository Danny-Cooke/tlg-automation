"""SNS subscriber: each hand-over the bot emails becomes an escalation in the
app and a push to everyone whose categories match.

The bot is not called and not changed for this (user, 2026-12-10): it already
publishes every hand-over to the escalations topic for the email
(src/bot/escalation.py notify / format_alert). Its message attributes carry
channel, sender_id and, since job 22, area and kind. Only "Needs you" messages
are hand-overs; bookings and cancellations the bot completed use other
subjects and are skipped, and so are spam and shadow drafts.
"""
from __future__ import annotations

import logging
import os

from . import categories, push
from .config import secret
from .store import Store, now_iso

log = logging.getLogger("team_app")
log.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

HANDOVER_PREFIX = "[TLG bot] Needs you"
CHANNEL_LABEL = {"messenger": "Facebook", "instagram": "Instagram"}
SNIPPET = 120


def parse_alert(body: str) -> dict:
    """Read the bot's email body (escalation.format_alert) into fields."""
    head, _, rest = body.partition("\n\nLatest message:\n")
    fields = {}
    for line in head.splitlines():
        key, sep, value = line.partition(": ")
        if sep:
            fields[key.strip().lower()] = value.strip()
    latest, _, after = rest.partition("\n\nRecent thread:\n")
    thread_block, _, footer = after.partition("\n\n")
    thread = []
    for line in thread_block.splitlines():
        if not line.startswith("  "):
            continue
        speaker, sep, text = line.strip().partition(": ")
        if sep and speaker in ("Client", "Bot", "Team"):
            thread.append({"from": speaker.lower(), "text": text})
        elif thread:  # a message with a line break inside it
            thread[-1]["text"] += "\n" + line.strip()
    return {
        "reason": fields.get("reason", ""),
        "for": fields.get("for", ""),
        "channel": fields.get("channel", ""),
        "client": fields.get("client", ""),
        "inbox_url": fields.get("open inbox", ""),
        "latest": latest.strip(),
        "thread": thread,
        "note": footer.strip(),
    }


def _attr(attrs: dict, name: str) -> str:
    value = (attrs or {}).get(name) or {}
    return str(value.get("Value") or value.get("StringValue") or "")


def from_sns(record: dict) -> dict | None:
    """One SNS record to an escalation item, or None when it is not a hand-over."""
    sns = record.get("Sns") or {}
    subject = sns.get("Subject") or ""
    attrs = sns.get("MessageAttributes") or {}
    kind = _attr(attrs, "kind")
    if not subject.startswith(HANDOVER_PREFIX) or kind in categories.EXCLUDED_KINDS:
        return None
    parsed = parse_alert(sns.get("Message") or "")
    area = _attr(attrs, "area")
    channel = _attr(attrs, "channel") or parsed["channel"]
    return {
        "id": sns.get("MessageId") or record.get("EventSubscriptionArn", "")[-36:],
        "received_at": sns.get("Timestamp") or now_iso(),
        "area": area if area in categories.AREA_KEYS else "general",
        "kind": kind,
        "categories": categories.keys_for(area, kind),
        "channel": channel,
        "sender_id": _attr(attrs, "sender_id"),
        "subject": subject,
        **{k: v for k, v in parsed.items() if k != "channel"},
    }


def notification(esc: dict) -> dict:
    title = " · ".join(filter(None, [categories.label("area:" + esc["area"]),
                                     categories.label("kind:" + esc["kind"]) if esc.get("kind") else ""]))
    who = esc.get("client") or "A client"
    where = CHANNEL_LABEL.get(esc.get("channel"), esc.get("channel") or "")
    text = esc.get("latest") or esc.get("reason") or ""
    if len(text) > SNIPPET:
        text = text[: SNIPPET - 1].rstrip() + "…"
    return {
        "title": title or "Needs you",
        "body": f"{who}{' (' + where + ')' if where else ''}: {text}",
        "url": f"/#/e/{esc['id']}",
        "tag": esc["id"],
    }


def fan_out(esc: dict, store: Store, send=None) -> dict:
    """Push to every active member whose categories match. Dead subscriptions are removed."""
    keys = secret()
    private_key = keys.get("vapid_private_key")
    sender = send or push.send
    if not private_key and send is None:
        log.warning("No VAPID key in the secret yet; escalation %s saved, nobody pushed", esc["id"])
        return {"sent": 0, "gone": 0, "failed": 0}
    payload = notification(esc)
    sent = gone = failed = 0
    for member in store.members():
        if member.get("status") != "active" or not categories.matches(member.get("categories"), esc["area"], esc["kind"]):
            continue
        for sub in store.subscriptions(member["fb_id"]):
            try:
                sender(sub, payload, private_key=private_key, subject=push.subject())
                sent += 1
            except push.Gone:
                store.delete_subscription(member["fb_id"], sub.get("endpoint", ""))
                gone += 1
            except Exception:  # noqa: BLE001 - one phone must not stop the rest
                log.exception("Push to %s failed", member.get("name"))
                failed += 1
    return {"sent": sent, "gone": gone, "failed": failed}


def lambda_handler(event: dict, context=None, store: Store | None = None, send=None) -> dict:
    store = store or Store()
    out = []
    for record in event.get("Records") or []:
        esc = from_sns(record)
        if esc is None:
            log.info("Skipped: %s", (record.get("Sns") or {}).get("Subject", "")[:100])
            continue
        store.put_escalation(esc)
        result = fan_out(esc, store, send)
        log.info("Escalation %s (%s, %s): %s", esc["id"], esc["area"], esc["kind"] or "-", result)
        out.append({"id": esc["id"], **result})
    return {"escalations": out}
