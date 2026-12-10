"""The AI post writer (plan job 22, stage 2): "nails, xmas style post please"
plus the photos gives three suggestions in the Page's own voice.

The voice is `persona/post-style.md`, built from 165 real posts on The
Looking Glass Shrewsbury page, and the examples are those posts themselves
(`persona/facebook-posts.json`). Both ship in the bundle under
team_app/persona/ (scripts/build_lambda.sh).

Claude is called the same way as the bot (Claude Platform on AWS, the
workspace in ANTHROPIC_AWS_WORKSPACE_ID). A call with photos can take longer
than the API's 30 s, so the handler runs it as a background job.
"""
from __future__ import annotations

import base64
import json
import logging
import os
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

log = logging.getLogger("team_app")

MODEL = os.environ.get("POSTS_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("POSTS_EFFORT", "low")
MAX_TOKENS = 4000
EXAMPLES = 40  # the newest posts, as examples of the voice
MAX_PHOTOS = 4  # photos shown to Claude; the post can carry more
# In the Lambda bundle the files sit next to this module; in the repo, in persona/.
_HERE = Path(__file__).resolve().parent
PERSONA = _HERE / "persona" if (_HERE / "persona").is_dir() else _HERE.parent.parent / "persona"

# Who people mean, so names, nicknames and hashtags come out right.
ARTISTS = {
    "Jess": "Jess (owner; nails: acrylics, BIAB, nail art; sometimes writes in the first person)",
    "Carmen": "Carmen (nails and fine-line tattoos; 'our tattoo queen'; #NailsByCarmen #TattoosByCarmen)",
    "Sav": "Sav / Savina (hand-painted nail art; 'Princess Savina of the North', 'our Sav'; #NailsBySav)",
    "Amber": "Amber, 'The Lash Goblin' (lashes, Hive lash lift, makeup, SFX; #TheLashGoblin)",
    "Lori-Dee": "Lori-Dee (hair: colour, curls, brunettes; 'our hair goddess'; #LoriDeeHair)",
    "Sophie": "Sophie (hair: blondes; 'our blonde queen'; #HairBySophie)",
    "Bernadette": "Bernadette (aesthetics at Re Fresh Aesthetics; calm, clinical, first person)",
    "Elissa": "Elissa (apprentice nail tech)",
    "Drew": "Drew (hair)",
}

class WriterError(Exception):
    """A short reason the team can read."""


SCHEMA = {
    "type": "object",
    "properties": {
        "suggestions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "label": {"type": "string", "description": "Two to four words on what makes this one different"},
                    "text": {"type": "string", "description": "The whole post, ready to publish"},
                },
                "required": ["label", "text"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["suggestions"],
    "additionalProperties": False,
}

RULES = """You write Facebook posts for The Looking Glass, a beauty salon in Shrewsbury
(nails, hair, lashes and makeup, tattoos, aesthetics), in the salon's own voice.
A member of the team gives you a short brief and usually photos of the work.

Give exactly three suggestions, each a complete post ready to publish:
1. A full post in the house showcase shape (hook line in an emoji pair, gush,
   detailed description of what is in the photos, credit the artist, a question,
   the sign-off line, hashtags).
2. A shorter, punchier one (three to five lines plus hashtags).
3. A different angle: an engagement question, a seasonal or story angle, or an
   offer post if the brief gives offer details.

Hard rules:
- Describe what is really in the photos: colours, shapes, techniques, details.
  Never describe things you cannot see. Without photos, write from the brief only.
- Never invent prices, dates, times, availability, offers, products or names.
  Use only what the brief says. If an offer post needs a detail that is missing,
  write it without that detail rather than guessing.
- Credit the artist the brief names, with their nickname and hashtag. If no
  artist is named, credit "our team" and do not guess.
- Aesthetics posts: no medical claims, no promises of results.
- British spelling. Emojis and exclamation marks as the examples use them.
- How to book: "Book via Fresha" or "Message the page to book"; never a URL.
- If the person asks for a change to an earlier draft, apply it to all three.
"""


@lru_cache(maxsize=1)
def system_prompt() -> str:
    style = (PERSONA / "post-style.md").read_text(encoding="utf-8")
    posts = json.loads((PERSONA / "facebook-posts.json").read_text(encoding="utf-8"))
    examples = "\n\n---\n\n".join(p for p in posts[:EXAMPLES] if len(p) > 60)
    team = "\n".join(f"- {v}" for v in ARTISTS.values())
    return (f"{RULES}\nThe team:\n{team}\n\n# The house style\n\n{style}\n\n"
            f"# Recent posts from the Page, newest first (examples of the voice)\n\n{examples}")


@lru_cache(maxsize=1)
def _client():
    from anthropic import AnthropicAWS

    return AnthropicAWS(max_retries=1, timeout=110)


def user_content(brief: str, artist: str, photos: list[bytes], draft: str = "", change: str = "",
                 today: datetime | None = None) -> list[dict]:
    today = today or datetime.now(ZoneInfo("Europe/London"))
    blocks: list[dict] = []
    for i, image in enumerate(photos[:MAX_PHOTOS]):
        media_type = "image/png" if image.startswith(b"\x89PNG") else "image/jpeg"
        blocks.append({"type": "text", "text": f"Photo {i + 1}:"})
        blocks.append({"type": "image", "source": {"type": "base64", "media_type": media_type,
                                                    "data": base64.b64encode(image).decode()}})
    lines = [f"Today is {today:%A %d %B %Y}.", f"Brief: {brief.strip() or '(no brief: write from the photos)'}"]
    who = ARTISTS.get(artist)
    lines.append(f"Artist: {who}" if who else "Artist: not named (credit 'our team').")
    if not photos:
        lines.append("No photos.")
    if draft.strip():
        lines.append(f"Earlier draft:\n{draft.strip()}")
    if change.strip():
        lines.append(f"Change wanted: {change.strip()}")
    blocks.append({"type": "text", "text": "\n".join(lines)})
    return blocks


def suggest(brief: str, artist: str = "", photos: list[bytes] | None = None, draft: str = "", change: str = "",
            client=None) -> list[dict]:
    """Three {label, text} suggestions. Raises WriterError with a short reason on failure."""
    client = client or _client()
    try:
        response = _create(client, brief, artist, photos, draft, change)
    except Exception as exc:  # noqa: BLE001 - any API failure: say so plainly, log the detail
        log.exception("Claude call failed")
        raise WriterError("The writer is not answering right now. Try again in a minute.") from exc
    return _parse(response)


def _create(client, brief, artist, photos, draft, change):
    return client.beta.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=[{"type": "text", "text": system_prompt(), "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user_content(brief, artist, photos or [], draft, change)}],
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )


def _parse(response) -> list[dict]:
    if response.stop_reason == "refusal":
        raise WriterError("The writer would not write this one. Try a different brief.")
    if response.stop_reason == "max_tokens":
        raise WriterError("The suggestions came out too long. Try again.")
    text = "".join(b.text for b in response.content if b.type == "text")
    try:
        items = json.loads(text)["suggestions"]
    except (ValueError, KeyError, TypeError) as exc:
        raise WriterError("The writer's answer could not be read. Try again.") from exc
    out = [{"label": str(s.get("label", "")).strip()[:60], "text": str(s.get("text", "")).strip()}
           for s in items if isinstance(s, dict) and str(s.get("text", "")).strip()]
    if not out:
        raise WriterError("No suggestions came back. Try again.")
    return out[:3]
