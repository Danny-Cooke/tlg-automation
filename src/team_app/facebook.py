"""Posting to The Looking Glass Facebook Page (plan job 22, stage 2).

The token is the "TLG Posts" system user's (Meta app "TLG Posts", never
expires; secret key `posts_page_token`), separate from the bot's on purpose.
It is swapped once per container for the Page's own token, which is what
the Pages API posts with.

A post with photos is made in two steps: each photo is uploaded to the Page
unpublished, then one feed post attaches them all. `published=False` makes
the whole post a hidden (unpublished) Page post: on the Page but not shown to
the public, seen by Page admins; `make_visible` publishes that same post
later, so it never appears twice.
"""
from __future__ import annotations

import json

GRAPH = "https://graph.facebook.com/v21.0"
TIMEOUT = 20


class PostError(Exception):
    """Facebook refused; the message is Meta's own, safe to show the team."""


def _http(http):
    if http is not None:
        return http
    import requests

    return requests


def _data(resp) -> dict:
    try:
        data = resp.json()
    except ValueError:
        data = {}
    if resp.status_code >= 400 or (isinstance(data, dict) and "error" in data):
        message = (data.get("error") or {}).get("message") if isinstance(data, dict) else ""
        raise PostError(message or f"Facebook answered {resp.status_code}")
    return data


_page_tokens: dict[tuple[str, str], str] = {}


def page_token(system_token: str, page_id: str, http=None) -> str:
    """The Page's own token for this system-user token (cached for the container)."""
    if not system_token or not page_id:
        raise PostError("Posting is not set up yet (no Page token)")
    key = (system_token, page_id)
    if key not in _page_tokens:
        data = _data(_http(http).get(f"{GRAPH}/{page_id}", params={"fields": "access_token", "access_token": system_token},
                                     timeout=TIMEOUT))
        _page_tokens[key] = data.get("access_token") or system_token
    return _page_tokens[key]


def upload_photo(token: str, page_id: str, image: bytes, http=None) -> str:
    data = _data(_http(http).post(f"{GRAPH}/{page_id}/photos",
                                  data={"published": "false", "access_token": token},
                                  files={"source": ("photo.jpg", image, "image/jpeg")}, timeout=60))
    return str(data["id"])


def create_post(token: str, page_id: str, message: str, photo_ids: list[str], published: bool, http=None) -> str:
    fields = {"message": message, "published": "true" if published else "false", "access_token": token}
    for i, photo_id in enumerate(photo_ids):
        fields[f"attached_media[{i}]"] = json.dumps({"media_fbid": photo_id})
    data = _data(_http(http).post(f"{GRAPH}/{page_id}/feed", data=fields, timeout=TIMEOUT))
    return str(data["id"])


def permalink(token: str, post_id: str, http=None) -> str:
    try:
        data = _data(_http(http).get(f"{GRAPH}/{post_id}", params={"fields": "permalink_url", "access_token": token},
                                     timeout=TIMEOUT))
    except PostError:
        return ""
    return data.get("permalink_url", "")


def make_visible(token: str, post_id: str, http=None) -> None:
    _data(_http(http).post(f"{GRAPH}/{post_id}", data={"is_published": "true", "access_token": token}, timeout=TIMEOUT))
