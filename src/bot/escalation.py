"""Tell Jess when the bot hands a conversation over."""
from __future__ import annotations

import json
import logging
import os
import re
import time
from functools import lru_cache

from .state import TEAM_MARK, Conversation

log = logging.getLogger(__name__)


def business_suite_link(channel: str, page_id: str) -> str:
    # Both channels are handled in the Meta Business Suite inbox for the page.
    return f"https://business.facebook.com/latest/inbox/all?asset_id={page_id}"


def format_alert(
    convo: Conversation, reason: str, last_user_text: str, page_id: str, to: str = "", bot_quiet: bool = True,
    no_reply: bool = False,
) -> tuple[str, str]:
    """Return (subject, body) for the escalation message. `to` names who should pick it up."""
    who = convo.client_name or convo.sender_id
    for_whom = f" for {to.title()}" if to else ""
    subject = f"[TLG bot] Needs you{for_whom}: {who} ({convo.channel})"
    lines = [
        f"Reason: {reason}",
        f"For: {to.title() or 'whoever is on the inbox'}",
        f"Channel: {convo.channel}",
        f"Client: {who}",
        f"Open inbox: {business_suite_link(convo.channel, page_id)}",
        "",
        "Latest message:",
        last_user_text,
        "",
        "Recent thread:",
    ]
    for turn in convo.thread()[-10:]:
        content = turn["content"]
        speaker = "Client" if turn["role"] == "user" else "Bot"
        if turn["role"] != "user" and content.startswith(TEAM_MARK):
            speaker, content = "Team", content[len(TEAM_MARK):].strip()
        lines.append(f"  {speaker}: {content}")
    lines += ["", ("This part is yours: the bot will not answer it. It still reads the thread and answers anything "
                   "else it can (a price, a booking), and it says nothing for half an hour after one of you replies.") if bot_quiet
              else "The bot is still answering on this thread; it has told the client you will sort this."]
    if no_reply:
        lines.append("The client has had no reply to this message: it is not the bot's to answer.")
    return subject, "\n".join(lines)


CHANNEL_SHORT = {"messenger": "FB", "instagram": "Insta"}
SNIPPET_CHARS = 50
_PICTURES = re.compile(r"\s*\[\d+ picture\(s\) attached\]$")


def who_for_team(convo: Conversation) -> str:
    """The client's name, or, when Meta will not give one, the start of the
    last thing they wrote, in quotes (user, 2026-11-10): Messenger's profile
    lookup is refused for the public, and a bare sender id told the team
    nothing. The sender id only when the thread has no client message at all."""
    if convo.client_name:
        return convo.client_name
    theirs = [t["content"] for t in convo.history if t.get("role") == "user"]
    if not theirs:
        return convo.sender_id
    for content in reversed(theirs):
        text = " ".join(_PICTURES.sub("", content).split())
        if text and not text.startswith("[attachment"):
            if len(text) > SNIPPET_CHARS:
                text = text[:SNIPPET_CHARS].rstrip() + "…"
            return f'"{text}"'
    return "picture, no text"


def format_telegram(
    convo: Conversation, page_id: str, *, area: str = "", kind: str = "", reason: str = "", no_reply: bool = False
) -> str:
    """The team's one-liner (user, 2026-10-20): `Nails: complaint: Danny Cooke: FB`,
    then the link that opens the thread. The model's reason goes on a third line
    when it adds something, for example the slot a client agreed to. `no_reply`
    marks an opening message the bot left alone (user, 2026-10-29): the client
    has had nothing back, so the line says so. With no name from Meta the
    name slot carries a snippet of their message instead (`who_for_team`)."""
    who = who_for_team(convo)
    channel = CHANNEL_SHORT.get(convo.channel, convo.channel or "?")
    first = f"{(area or 'general').capitalize()}: {kind or 'needs you'}: {who}: {channel}"
    if no_reply:
        first += ", no reply sent"
    lines = [first, business_suite_link(convo.channel, page_id)]
    if reason and reason.lower() not in (kind.lower(), ""):
        lines.append(reason)
    return "\n".join(lines)


EMAIL_ONLY_KINDS = frozenset({"spam", "shadow draft"})


def notify(
    convo: Conversation, reason: str, last_user_text: str, *,
    to: str = "", area: str = "", kind: str = "", bot_quiet: bool = True, no_reply: bool = False, sns=None, telegram=None,
) -> None:
    """Email the escalation topic and post the one-liner to the team's Telegram group.
    Telegram is the point where the bot cannot continue, not a running
    commentary (user, 2026-10-21): spam and shadow-mode drafts go to email only."""
    page_id = os.environ.get("META_PAGE_ID", "")
    if kind not in EMAIL_ONLY_KINDS:
        poster = telegram or _telegram().post_handover
        try:
            poster(format_telegram(convo, page_id, area=area, kind=kind, reason=reason, no_reply=no_reply))
        except Exception:  # noqa: BLE001 - Telegram must never break the hand-over
            log.exception("Telegram hand-over failed")
    topic_arn = os.environ.get("ESCALATION_TOPIC_ARN")
    subject, body = format_alert(convo, reason, last_user_text, page_id, to, bot_quiet, no_reply)
    if not topic_arn:
        log.warning("ESCALATION_TOPIC_ARN not set; would have sent: %s", subject)
        return
    attributes = {
        "channel": {"DataType": "String", "StringValue": convo.channel or "unknown"},
        "sender_id": {"DataType": "String", "StringValue": convo.sender_id},
    }
    # Area and kind for the team app's categories (plan job 22). SNS rejects
    # an empty string value, so an unset one is left out.
    for key, value in (("area", area), ("kind", kind)):
        if value:
            attributes[key] = {"DataType": "String", "StringValue": value}
    client = sns or _sns()
    client.publish(
        TopicArn=topic_arn,
        Subject=subject[:100],  # SNS subject limit
        Message=body,
        MessageAttributes=attributes,
    )
    log.info("Escalated %s", json.dumps({"sender_id": convo.sender_id, "reason": reason}))


def notify_booking(convo: Conversation, summary: str, appointment_id: str, *, kind: str = "booked by the bot", area: str = "nails",
                   sns=None) -> None:
    """The bot has just put an appointment into Fresha, or taken one out: the
    ops topic gets it for the record. Nothing goes to Telegram: a booking the
    bot completed needs nobody (user, 2026-10-21), and Fresha's own diary and
    notifications tell the team. Best effort."""
    page_id = os.environ.get("META_PAGE_ID", "")
    topic_arn = os.environ.get("OPS_TOPIC_ARN")
    if not topic_arn:
        log.info("OPS_TOPIC_ARN not set; booking not emailed: %s", summary)
        return
    who = convo.client_name or convo.sender_id
    verb = kind.split(" by ")[0].capitalize()  # Booked / Cancelled
    body = "\n".join([
        f"{kind.capitalize()}: {summary}",
        f"Area: {area}",
        f"Fresha appointment: {appointment_id}",
        f"Channel: {convo.channel}",
        f"Client: {who}",
        f"Open inbox: {business_suite_link(convo.channel, page_id)}",
    ])
    try:
        (sns or _sns()).publish(TopicArn=topic_arn, Subject=f"[TLG bot] {verb}: {summary}"[:100], Message=body)
    except Exception:  # noqa: BLE001
        log.exception("Booking email failed")


def notify_new_message(convo: Conversation, text: str, timestamp_ms: int = 0, *, reply: str | None = None, sns=None) -> None:
    """Simple mode: tell the ops topic (you, not Jess) what arrived and what went back."""
    topic_arn = os.environ.get("OPS_TOPIC_ARN")
    page_id = os.environ.get("META_PAGE_ID", "")
    when = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(timestamp_ms / 1000)) if timestamp_ms else "unknown time"
    subject = f"[TLG bot] New {convo.channel} message from {convo.sender_id}"
    body = "\n".join(
        [
            f"Channel: {convo.channel}",
            f"Sender: {convo.sender_id}",
            f"Received: {when}",
            f"Open inbox: {business_suite_link(convo.channel, page_id)}",
            "",
            "Message:",
            text,
            "",
            "Reply sent:" if reply else "Reply: none sent (no page token configured).",
            *( [reply] if reply else [] ),
            "",
            f"Thread so far: {len(convo.history)} message(s) stored.",
        ]
    )
    if not topic_arn:
        log.warning("OPS_TOPIC_ARN not set; would have sent: %s", subject)
        return
    (sns or _sns()).publish(TopicArn=topic_arn, Subject=subject[:100], Message=body)
    log.info("Listen notice sent for %s", convo.sender_id)


@lru_cache(maxsize=1)
def _sns():
    import boto3

    return boto3.client("sns")


def _telegram():
    from . import telegram

    return telegram
