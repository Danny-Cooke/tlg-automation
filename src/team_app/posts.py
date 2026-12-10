"""Posts (plan job 22, stage 2): photos and text, the AI writer, the approval
queue and publishing to the Facebook Page. Each function returns
(status, body) for handler.py to wrap.

    POST /api/media                     {"data": "<base64 jpeg/png>"} -> {"id", "url"}
    POST /api/posts/suggest             {"brief", "artist", "media": [ids], "draft", "change"} -> {"job"}
    GET  /api/posts/suggest/{job}       {"status": "working"|"done"|"failed", "suggestions": [...], "error"}
    GET  /api/posts                     newest first; admins see everyone's, users their own; ?before=<cursor>
    POST /api/posts                     {"text", "media": [ids], "visible": bool}
    GET  /api/posts/{id}
    POST /api/posts/{id}/approve        admins: {"visible": bool, "text": optional edit}
    POST /api/posts/{id}/reject         admins: {"note": "..."}
    POST /api/posts/{id}/visible        admins: publish a hidden post

Who does what (user, 2026-12-10): admins (Danny, Jess, Carmen) publish
straight away; users' posts (Lori-Dee, Sophie) wait for an admin to approve.
"Visible" off makes an unpublished Page post: on the Page, hidden from the
public, seen by admins; "Make visible" publishes that same post. Facebook
only for now: Instagram cannot hide a post and is not set up yet.

Post statuses: pending (waiting for an admin), published (public), hidden
(unpublished test post), rejected, failed (Facebook refused; the error is kept
and an admin can try again with approve).
"""
from __future__ import annotations

import logging
import os
import secrets

from . import facebook, media, push, writer
from .config import secret
from .store import Store, now_iso

log = logging.getLogger("team_app")

MAX_TEXT = 5000
MAX_PHOTOS = 10
PAGE = 30
PRIVATE = {"PK", "SK", "GSI1PK", "GSI1SK", "ttl"}


def _public(item: dict | None) -> dict | None:
    return None if item is None else {k: v for k, v in item.items() if k not in PRIVATE}


def _is_admin(member: dict) -> bool:
    return member.get("role") == "admin"


def page_id() -> str:
    return secret().get("posts_page_id") or os.environ.get("POSTS_PAGE_ID", "")


def media_url(media_id: str) -> str:
    return "/" + media.key(media_id)


# -- photos -------------------------------------------------------------------

def upload(body: dict, member: dict, store: Store, bucket) -> tuple[int, dict]:
    try:
        data, content_type = media.decode(str(body.get("data") or ""))
    except media.BadImage as exc:
        return 400, {"error": str(exc)}
    media_id = secrets.token_urlsafe(12)
    bucket.put(media_id, data, content_type)
    store.put_media({"id": media_id, "owner": member["fb_id"], "content_type": content_type, "bytes": len(data),
                     "created_at": now_iso()})
    return 200, {"id": media_id, "url": media_url(media_id)}


def _own_media(ids, member: dict, store: Store, owner: str | None = None) -> list[str] | str:
    """The photo ids if they all exist and belong to the author; else an error message."""
    if not isinstance(ids, list):
        return []
    ids = [str(i) for i in ids][:MAX_PHOTOS + 1]
    if len(ids) > MAX_PHOTOS:
        return f"{MAX_PHOTOS} photos at most"
    for media_id in ids:
        rec = store.media(media_id)
        if not rec or rec.get("owner") not in {owner or member["fb_id"], member["fb_id"]}:
            return "One of the photos was not found. Add it again."
    return ids


# -- the AI writer, as a background job ----------------------------------------------------

def start_suggest(body: dict, member: dict, store: Store, invoke) -> tuple[int, dict]:
    ids = _own_media(body.get("media"), member, store)
    if isinstance(ids, str):
        return 400, {"error": ids}
    brief = str(body.get("brief") or "")[:1000]
    if not brief.strip() and not ids:
        return 400, {"error": "Say what the post is about, or add a photo"}
    job = {"id": secrets.token_urlsafe(12), "fb_id": member["fb_id"], "status": "working", "brief": brief,
           "artist": str(body.get("artist") or "")[:40], "media": ids, "draft": str(body.get("draft") or "")[:MAX_TEXT],
           "change": str(body.get("change") or "")[:500], "created_at": now_iso()}
    store.put_job(job)
    invoke({"tlg_job": "suggest", "job_id": job["id"]})
    return 202, {"job": job["id"]}


def run_suggest(job_id: str, store: Store, bucket, client=None) -> None:
    """The background half: called from a self-invocation, never over HTTP."""
    job = store.job(job_id)
    if not job or job.get("status") != "working":
        return
    job = _public(job)
    try:
        photos = [bucket.get(m) for m in job.get("media") or []][:writer.MAX_PHOTOS]
        job["suggestions"] = writer.suggest(job["brief"], job.get("artist", ""), photos, job.get("draft", ""),
                                            job.get("change", ""), client=client)
        job["status"] = "done"
    except writer.WriterError as exc:
        job["status"], job["error"] = "failed", str(exc)
    except Exception:  # noqa: BLE001 - the app must hear back, whatever went wrong
        log.exception("Post writer failed")
        job["status"], job["error"] = "failed", "The writer is not answering right now. Try again in a minute."
    store.put_job(job)


def get_suggest(job_id: str, member: dict, store: Store) -> tuple[int, dict]:
    job = store.job(job_id)
    if not job or job.get("fb_id") != member["fb_id"]:
        return 404, {"error": "not found"}
    return 200, {"status": job.get("status"), "suggestions": job.get("suggestions") or [], "error": job.get("error", "")}


# -- posts --------------------------------------------------------------------

def _view(post: dict) -> dict:
    out = _public(post)
    out["media_urls"] = [media_url(m) for m in post.get("media") or []]
    out["cursor"] = post.get("GSI1SK", "")
    return out


def list_posts(query: dict, member: dict, store: Store) -> tuple[int, dict]:
    admin = _is_admin(member)
    items, before, more = [], query.get("before", ""), False
    for _ in range(5):
        page = store.posts(limit=PAGE, before=before)
        more = len(page) == PAGE
        for post in page:
            if len(items) == PAGE:
                break
            if admin or post.get("author_fb_id") == member["fb_id"]:
                items.append(_view(post))
            before = post["GSI1SK"]
        else:
            if more and len(items) < PAGE:
                continue
        break
    return 200, {"posts": items, "next": before if (more or len(items) == PAGE) else ""}


def get_post(post_id: str, member: dict, store: Store) -> tuple[int, dict]:
    post = store.post(post_id)
    if not post or not (_is_admin(member) or post.get("author_fb_id") == member["fb_id"]):
        return 404, {"error": "not found"}
    return 200, _view(post)


def create(body: dict, member: dict, store: Store, bucket, http=None, send=None) -> tuple[int, dict]:
    text = str(body.get("text") or "").strip()
    ids = _own_media(body.get("media"), member, store)
    if isinstance(ids, str):
        return 400, {"error": ids}
    if not text and not ids:
        return 400, {"error": "Write something or add a photo"}
    if len(text) > MAX_TEXT:
        return 400, {"error": f"{MAX_TEXT} characters at most"}
    post = {"id": secrets.token_urlsafe(12), "author_fb_id": member["fb_id"], "author_name": member.get("name", ""),
            "text": text, "media": ids, "visible": bool(body.get("visible")), "channels": ["facebook"],
            "status": "pending", "created_at": now_iso()}
    if not _is_admin(member):
        store.put_post(post)
        _tell_admins(post, store, send)
        log.info("Post %s from %s waits for approval", post["id"], post["author_name"])
        return 200, _view(post)
    post["decided_by"], post["decided_at"] = member.get("name", ""), now_iso()
    return _publish(post, store, bucket, http)


def approve(post_id: str, body: dict, admin: dict, store: Store, bucket, http=None, send=None) -> tuple[int, dict]:
    post = store.post(post_id)
    if not post:
        return 404, {"error": "not found"}
    post = _public(post)
    if post.get("status") not in ("pending", "failed"):
        return 400, {"error": "This post is not waiting for approval"}
    if "text" in body:
        text = str(body.get("text") or "").strip()
        if not text and not post.get("media"):
            return 400, {"error": "Write something or add a photo"}
        post["text"] = text[:MAX_TEXT]
    if "visible" in body:
        post["visible"] = bool(body.get("visible"))
    post["decided_by"], post["decided_at"] = admin.get("name", ""), now_iso()
    status, out = _publish(post, store, bucket, http)
    if status == 200 and post.get("author_fb_id") != admin["fb_id"]:
        where = "is on the Page" if post["visible"] else "is on the Page as a hidden test post"
        _tell(post["author_fb_id"], {"title": "Post approved", "body": f"{admin.get('name', 'An admin')} approved your post. It {where}.",
                                     "url": f"/#/posts/{post['id']}", "tag": f"post-{post['id']}"}, store, send)
    return status, out


def reject(post_id: str, body: dict, admin: dict, store: Store, send=None) -> tuple[int, dict]:
    post = store.post(post_id)
    if not post:
        return 404, {"error": "not found"}
    post = _public(post)
    if post.get("status") not in ("pending", "failed"):
        return 400, {"error": "This post is not waiting for approval"}
    post.update(status="rejected", note=str(body.get("note") or "")[:500], decided_by=admin.get("name", ""), decided_at=now_iso())
    store.put_post(post)
    if post.get("author_fb_id") != admin["fb_id"]:
        _tell(post["author_fb_id"], {"title": "Post not approved", "body": post["note"] or f"{admin.get('name', 'An admin')} did not approve your post.",
                                     "url": f"/#/posts/{post['id']}", "tag": f"post-{post['id']}"}, store, send)
    return 200, _view(post)


def make_visible(post_id: str, admin: dict, store: Store, http=None) -> tuple[int, dict]:
    post = store.post(post_id)
    if not post:
        return 404, {"error": "not found"}
    post = _public(post)
    if post.get("status") != "hidden" or not post.get("fb_post_id"):
        return 400, {"error": "Only a hidden post can be made visible"}
    try:
        token = facebook.page_token(secret().get("posts_page_token", ""), page_id(), http)
        facebook.make_visible(token, post["fb_post_id"], http)
    except facebook.PostError as exc:
        return 502, {"error": f"Facebook said: {exc}"}
    post.update(status="published", visible=True, made_visible_by=admin.get("name", ""), made_visible_at=now_iso())
    store.put_post(post)
    log.info("Post %s made visible by %s", post_id, admin.get("name"))
    return 200, _view(post)


def _publish(post: dict, store: Store, bucket, http=None) -> tuple[int, dict]:
    try:
        token = facebook.page_token(secret().get("posts_page_token", ""), page_id(), http)
        photo_ids = [facebook.upload_photo(token, page_id(), bucket.get(m), http) for m in post.get("media") or []]
        post["fb_post_id"] = facebook.create_post(token, page_id(), post.get("text", ""), photo_ids, post["visible"], http)
        post["permalink"] = facebook.permalink(token, post["fb_post_id"], http)
    except facebook.PostError as exc:
        post.update(status="failed", error=str(exc))
        store.put_post(post)
        log.warning("Post %s failed: %s", post["id"], exc)
        return 502, {"error": f"Facebook said: {exc}", "post": _view(post)}
    post["status"] = "published" if post["visible"] else "hidden"
    post.pop("error", None)
    post["published_at"] = now_iso()
    store.put_post(post)
    log.info("Post %s %s (fb %s)", post["id"], post["status"], post["fb_post_id"])
    return 200, _view(post)


# -- notifications ---------------------------------------------------------------

def _tell(fb_id: str, payload: dict, store: Store, send=None) -> None:
    keys = secret()
    for sub in store.subscriptions(fb_id):
        try:
            (send or push.send)(sub, payload, private_key=keys.get("vapid_private_key", ""), subject=push.subject())
        except push.Gone:
            store.delete_subscription(fb_id, sub.get("endpoint", ""))
        except Exception:  # noqa: BLE001 - a notification must never stop the post
            log.exception("Post notification failed")


def _tell_admins(post: dict, store: Store, send=None) -> None:
    preview = (post.get("text") or "Photos").replace("\n", " ")
    payload = {"title": f"Post for approval from {post.get('author_name') or 'the team'}",
               "body": preview[:120], "url": f"/#/posts/{post['id']}", "tag": f"post-{post['id']}"}
    for m in store.members():
        if m.get("role") == "admin" and m.get("status") == "active":
            _tell(m["fb_id"], payload, store, send)
