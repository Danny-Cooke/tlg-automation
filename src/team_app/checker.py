"""The post checker (plan job 22, user 2026-12-11): before a post goes on the
Page, Claude looks at the photos and text for real copyright or Meta-policy
risks that could get the Page restricted or banned, and says so briefly.

It advises; it does not nag. Nothing found: no extra screen. "warn" or
"serious": a short note, and the person changes it or sends it anyway.
Every post from Lori-Dee or Sophie waits for an admin regardless (user,
2026-12-12); the findings stay on the post for the admin to read.

Same Claude Platform on AWS workspace and model as the writer (writer.py).
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging

from . import writer

log = logging.getLogger("team_app")

MAX_PHOTOS = 6

SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["ok", "warn", "serious"]},
        "issues": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "what": {"type": "string", "description": "the problem, one plain sentence"},
                    "fix": {"type": "string", "description": "what to change, one plain sentence"},
                },
                "required": ["what", "fix"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["verdict", "issues"],
    "additionalProperties": False,
}

SYSTEM = """You check social media posts for The Looking Glass, a hair, nails and beauty salon in Shrewsbury (UK), before they go on the salon's Facebook Page (and, when boosted, as adverts on Facebook and Instagram). The staff take photos of their own work on clients and write cheerful posts about it. That is normal and fine.

Your only job: spot real risks that could get the post removed, the advert rejected, or the Page restricted or banned. Be quiet otherwise. Most posts are fine: answer "ok" with no issues. Do not comment on style, spelling, tone, emojis, hashtags, length, or marketing quality. Do not raise hypothetical or unlikely problems. Never flag a photo just because a client's face, hands or nails are in it.

Flag only these, and only when clearly present:
- Copyright: a photo that is plainly not the salon's own (a professional or celebrity photo, a magazine or brand campaign image, a watermark or another salon's or creator's handle on it, a screenshot of someone else's post); song lyrics quoted at length; film/TV stills or characters used as the main image.
- Trademarks used as if the salon were the brand or endorsed by it (for example a brand logo as the main image, "official" claims). Naming the products used (OPI, The Gel Bottle, etc.) is fine.
- Meta advertising and community standards: before-and-after photos or text that shame body image or promise weight loss; medical or health claims (cures, treats a condition, guaranteed results); prescription-only treatments (for example Botox) promoted to the public; nudity or sexual content; content showing or targeting under-18s in a way Meta restricts; dangerous procedures.
- Promotions that break Facebook's rules: "like and share to win", "tag your friends to enter" or other personal-timeline sharing as a condition of a giveaway.
- Personal data: a client's full name together with phone number, address or booking details; a readable card, letter or screen with someone's details.
- Hateful, discriminatory or misleading claims (fake reviews, false prices "free" when it is not).

verdict:
- "ok": nothing above. issues must be empty.
- "warn": a real but fixable risk where posting is unwise without a change.
- "serious": a clear breach likely to get the post removed or the Page penalised (for example a photo that is clearly someone else's work, a share-to-win giveaway, nudity, medical cure claims).

Each issue: "what" in one short plain sentence a salon worker understands, "fix" in one short sentence. British English. At most three issues."""


class CheckError(Exception):
    """The checker could not run; the reason is short and safe to show."""


def fingerprint(text: str, media: list[str]) -> str:
    """Ties a check to the exact words and photos it looked at."""
    return hashlib.sha256(json.dumps([text.strip(), list(media)]).encode()).hexdigest()[:32]


def content(text: str, photos: list[bytes]) -> list[dict]:
    blocks: list[dict] = []
    for img in photos[:MAX_PHOTOS]:
        kind = "image/png" if img[:4] == b"\x89PNG" else "image/jpeg"
        blocks.append({"type": "image", "source": {"type": "base64", "media_type": kind,
                                                   "data": base64.b64encode(img).decode()}})
    note = f"{len(photos)} photo(s) attached above." if photos else "No photos."
    blocks.append({"type": "text", "text": f"{note}\n\nPost text:\n{text.strip() or '(no text)'}"})
    return blocks


def check(text: str, photos: list[bytes] | None = None, client=None) -> dict:
    """{"verdict": "ok"|"warn"|"serious", "issues": [{"what", "fix"}]}. Raises CheckError."""
    client = client or writer._client()
    try:
        response = client.beta.messages.create(
            model=writer.MODEL,
            max_tokens=1500,
            system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": content(text, photos or [])}],
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except Exception as exc:  # noqa: BLE001 - any API failure: say so plainly, log the detail
        log.exception("Post check failed")
        raise CheckError("The checker is not answering right now.") from exc
    if response.stop_reason == "refusal":
        # Claude would not look at it: that alone is worth a human's eye.
        return {"verdict": "serious", "issues": [{"what": "The checker would not review this post.",
                                                  "fix": "Ask Jess, Carmen or Danny to look at it."}]}
    text_out = "".join(b.text for b in response.content if b.type == "text")
    try:
        data = json.loads(text_out)
    except ValueError as exc:
        raise CheckError("The checker's answer could not be read.") from exc
    verdict = data.get("verdict") if data.get("verdict") in ("ok", "warn", "serious") else "ok"
    issues = [{"what": str(i.get("what", "")).strip()[:300], "fix": str(i.get("fix", "")).strip()[:300]}
              for i in data.get("issues") or [] if isinstance(i, dict) and str(i.get("what", "")).strip()][:3]
    if verdict != "ok" and not issues:
        verdict = "ok"
    return {"verdict": verdict, "issues": issues if verdict != "ok" else []}
