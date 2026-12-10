"""Notification categories: the bot's areas and kinds of hand-over.

Each person ticks the categories they want on the preferences page. An
escalation matches a person when its area OR its kind is ticked, so Sophie
ticking "Hair" gets every hair hand-over, and Jess ticking "Complaints" gets
every complaint whatever the area.

The keys are the bot's own values (src/bot/brain.py AREAS and
ESCALATION_KINDS); tests/test_team_app.py checks they stay in step. Spam and
shadow drafts are never shown (EXCLUDED_KINDS).
"""
from __future__ import annotations

AREAS: list[tuple[str, str]] = [
    ("nails", "Nails"),
    ("hair", "Hair"),
    ("beauty", "Lashes & beauty"),
    ("aesthetics", "Aesthetics"),
    ("tattoos", "Tattoos"),
    ("general", "General"),
]

KINDS: list[tuple[str, str]] = [
    ("complaint", "Complaints"),
    ("booking", "Bookings"),
    ("cancellation or rebooking", "Cancellations & rebooking"),
    ("cancellation fee", "Cancellation fees"),
    ("quote", "Quotes"),
    ("patch test", "Patch tests"),
    ("can't assist anymore", "Bot can't help"),
]

EXCLUDED_KINDS = frozenset({"spam", "shadow draft"})

AREA_KEYS = [k for k, _ in AREAS]
KIND_KEYS = [k for k, _ in KINDS]
ALL_KEYS = ["area:" + k for k in AREA_KEYS] + ["kind:" + k for k in KIND_KEYS]


def catalogue() -> dict:
    """What the preferences page shows."""
    return {
        "areas": [{"key": "area:" + k, "label": label} for k, label in AREAS],
        "kinds": [{"key": "kind:" + k, "label": label} for k, label in KINDS],
    }


def keys_for(area: str, kind: str) -> list[str]:
    """The category keys an escalation falls under. No area counts as general."""
    area = area if area in AREA_KEYS else "general"
    keys = ["area:" + area]
    if kind in KIND_KEYS:
        keys.append("kind:" + kind)
    return keys


def matches(chosen, area: str, kind: str) -> bool:
    return bool(set(chosen or ()) & set(keys_for(area, kind)))


def clean(chosen) -> list[str]:
    """Only known keys, in catalogue order."""
    wanted = set(chosen or ())
    return [k for k in ALL_KEYS if k in wanted]


def label(key: str) -> str:
    group, _, value = key.partition(":")
    pairs = AREAS if group == "area" else KINDS
    return dict(pairs).get(value, value)
