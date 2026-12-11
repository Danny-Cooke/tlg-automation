"""Posts (plan job 22, stage 2): photos and text, the AI writer, the content
checker, publishing to the Facebook Page and boosting posts as adverts. Each function returns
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
    POST /api/posts/check               {"text", "media"} -> {"job"}: the content checker (checker.py)
    GET  /api/posts/check/{job}         {"status", "verdict": "ok"|"warn"|"serious", "issues": [...], "error"}
    POST /api/posts/{id}/boost          {boost settings}: starts the advert (users: within their limit)
    POST /api/posts/{id}/boosts/{b}/retry     the asker or an admin: try a failed boost again
    POST /api/posts/{id}/boosts/{b}/stop      the asker or an admin: end a running advert early
    GET  /api/ads/search?kind=interest|place&q=   Meta's interests and UK places
    POST /api/ads/estimate              {boost settings} -> {"low", "high"} people

Who does what (user, 2026-12-11): everyone posts and boosts straight away.
Before a post goes on, the checker (Claude) looks for real copyright or
Meta-policy risks: nothing found, no extra screen; a "warn" is advice the
person can post past; a "serious" finding holds Lori-Dee's or Sophie's post
for an admin (Danny, Jess, Carmen), who is notified and approves or turns it
down. Admins only get the advice. A user's post must carry a finished check
of exactly its words and photos (`check`, a job id); if the checker is down
the post goes on unchecked.

"Visible" off makes an unpublished Page post: on the Page, hidden from the
public, seen by admins; "Make visible" publishes that same post. Posts go on
Facebook only (Instagram cannot hide a post); adverts show on both.

Advert limit (user, 2026-12-11): users have £60 each (`ad_limit_pence` on
the member, default AD_LIMIT_PENCE); admins have none. A boost's whole budget
comes off the limit when it starts; stopping it early gives back what Meta
did not spend. A boost that would go over is refused. When a user runs out,
admins are told; once she has paid, an admin resets her limit on the Team
page (POST /api/team/{fb_id}/ad-reset), which keeps a record.

Boosts (adverts, see ads.py) live on their post, `post["boosts"]`, newest
last. Boost statuses: pending (on a held post: starts when an admin approves
the post), rejected, failed (Meta refused, or over the limit; can be tried
again), review (Meta is checking it), running, problem, refused (Meta turned
it down), stopped, finished. Results (spend, reach, clicks) are read from
Meta when a post is opened, at most every few minutes.

Post statuses: pending (held by the checker, waiting for an admin), published (public), hidden
(unpublished test post), rejected, failed (Facebook refused; the error is kept
and an admin can try again with approve).
"""
from __future__ import annotations

import logging
import os
import secrets
from datetime import datetime, timedelta, timezone

from . import ads, checker, facebook, media, push, writer
from .config import secret
from .store import Store, now_iso

log = logging.getLogger("team_app")

MAX_TEXT = 5000
MAX_PHOTOS = 10
PAGE = 30
REFRESH_SECONDS = 300
LIVE = {"review", "running", "problem"}
AD_LIMIT_PENCE = int(os.environ.get("TEAM_AD_LIMIT_PENCE", "6000"))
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


# -- the content checker, as a background job -------------------------------------------

def start_check(body: dict, member: dict, store: Store, invoke) -> tuple[int, dict]:
    ids = _own_media(body.get("media"), member, store)
    if isinstance(ids, str):
        return 400, {"error": ids}
    text = str(body.get("text") or "").strip()[:MAX_TEXT]
    job = {"id": secrets.token_urlsafe(12), "kind": "check", "fb_id": member["fb_id"], "status": "working",
           "text": text, "media": ids, "fingerprint": checker.fingerprint(text, ids), "created_at": now_iso()}
    store.put_job(job)
    invoke({"tlg_job": "check", "job_id": job["id"]})
    return 202, {"job": job["id"]}


def run_check(job_id: str, store: Store, bucket, client=None) -> None:
    job = store.job(job_id)
    if not job or job.get("status") != "working" or job.get("kind") != "check":
        return
    job = _public(job)
    try:
        photos = [bucket.get(m) for m in job.get("media") or []]
        job.update(checker.check(job.get("text", ""), photos, client=client), status="done")
    except checker.CheckError as exc:
        job["status"], job["error"] = "failed", str(exc)
    except Exception:  # noqa: BLE001 - the app must hear back, whatever went wrong
        log.exception("Post check failed")
        job["status"], job["error"] = "failed", "The checker is not answering right now."
    store.put_job(job)


def get_check(job_id: str, member: dict, store: Store) -> tuple[int, dict]:
    job = store.job(job_id)
    if not job or job.get("fb_id") != member["fb_id"] or job.get("kind") != "check":
        return 404, {"error": "not found"}
    return 200, {"status": job.get("status"), "verdict": job.get("verdict", ""), "issues": job.get("issues") or [],
                 "error": job.get("error", "")}


def _check_for(body: dict, text: str, ids: list[str], member: dict, store: Store) -> dict | str:
    """The finished check of exactly this post, as {"verdict", "issues"}; or an error message."""
    job = store.job(str(body.get("check") or "")) if body.get("check") else None
    if not job or job.get("fb_id") != member["fb_id"] or job.get("kind") != "check" or job.get("status") == "working":
        return "Check the post first"
    if job.get("fingerprint") != checker.fingerprint(text, ids):
        return "The post changed after it was checked. Check it again."
    if job.get("status") == "failed":
        return {"verdict": "unchecked", "issues": []}
    return {"verdict": job.get("verdict", "ok"), "issues": job.get("issues") or []}


# -- posts --------------------------------------------------------------------

def _view(post: dict) -> dict:
    out = _public(post)
    out["media_urls"] = [media_url(m) for m in post.get("media") or []]
    out["cursor"] = post.get("GSI1SK", "")
    out["boosts"] = [_boost_view(b) for b in post.get("boosts") or []]
    out["waiting"] = _needs_admin(post)
    return out


def _boost_view(boost: dict) -> dict:
    return {**boost, "summary": ads.summary(boost), "goal_name": ads.GOAL_NAMES.get(boost.get("goal"), "")}


def _needs_admin(post: dict) -> bool:
    return post.get("status") in ("pending", "failed")


def waiting_count(store: Store) -> int:
    """Posts waiting for an admin, among the newest 150 (for the Approvals badge)."""
    count, before = 0, ""
    for _ in range(3):
        page = store.posts(limit=50, before=before)
        count += sum(1 for p in page if _needs_admin(p))
        if len(page) < 50:
            break
        before = page[-1]["GSI1SK"]
    return count


def list_posts(query: dict, member: dict, store: Store) -> tuple[int, dict]:
    admin = _is_admin(member)
    only_waiting = admin and query.get("waiting") == "1"
    items, before, more = [], query.get("before", ""), False
    for _ in range(5):
        page = store.posts(limit=PAGE, before=before)
        more = len(page) == PAGE
        for post in page:
            if len(items) == PAGE:
                break
            if (admin or _mine(post, member)) and (not only_waiting or _needs_admin(post)):
                items.append(_view(post))
            before = post["GSI1SK"]
        else:
            if more and len(items) < PAGE:
                continue
        break
    return 200, {"posts": items, "next": before if (more or len(items) == PAGE) else ""}


def _mine(post: dict, member: dict) -> bool:
    """The author's, or one they asked to boost."""
    return post.get("author_fb_id") == member["fb_id"] or any(
        b.get("requested_by_fb_id") == member["fb_id"] for b in post.get("boosts") or [])


def get_post(post_id: str, member: dict, store: Store, http=None) -> tuple[int, dict]:
    post = store.post(post_id)
    if not post or not (_is_admin(member) or _mine(post, member)):
        return 404, {"error": "not found"}
    post = _public(post)
    if _refresh_boosts(post, http):
        store.put_post(post)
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
    admin = _is_admin(member)
    check = _check_for(body, text, ids, member, store) if (body.get("check") or not admin) else None
    if isinstance(check, str):
        return 400, {"error": check}
    post = {"id": secrets.token_urlsafe(12), "author_fb_id": member["fb_id"], "author_name": member.get("name", ""),
            "text": text, "media": ids, "visible": bool(body.get("visible")), "channels": ["facebook"],
            "status": "pending", "created_at": now_iso(), "boosts": []}
    if check:
        post["check"] = check
    if body.get("boost"):
        try:
            new = _new_boost(body["boost"], member)
        except ads.AdError as exc:
            return 400, {"error": str(exc)}
        over = _over_limit(member, new, store)
        if over:
            return 400, {"error": over}
        post["boosts"].append(new)
    if not admin and check and check["verdict"] == "serious":
        store.put_post(post)
        _tell_admins(post, store, send)
        log.info("Post %s from %s held by the checker", post["id"], post["author_name"])
        return 200, _view(post)
    status, out = _publish(post, store, bucket, http)
    if status == 200 and post["boosts"]:
        _launch(post, post["boosts"][-1], member, store, http, send)
        out = _view(post)
    elif status != 200 and not admin:
        _tell_admins(post, store, send, {"title": f"Approval needed: Facebook refused {post.get('author_name') or 'someone'}'s post",
                                         "body": post.get("error", "")[:120], "url": f"/#/posts/{post['id']}", "tag": f"post-{post['id']}"})
    return status, out


def approve(post_id: str, body: dict, admin: dict, store: Store, bucket, http=None, send=None) -> tuple[int, dict]:
    """A post the checker held (or one Facebook refused): post it, with its boost unless the admin unticks it."""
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
    boost = next((b for b in post.get("boosts") or [] if b.get("status") == "pending"), None)
    if boost and body.get("boost", True) is False:
        boost.update(status="rejected", note="Posted without the boost", decided_by=admin.get("name", ""), decided_at=now_iso())
        boost = None
    post["decided_by"], post["decided_at"] = admin.get("name", ""), now_iso()
    status, out = _publish(post, store, bucket, http)
    if status != 200:
        return status, out
    if boost:
        _launch(post, boost, admin, store, http, send)
    if post.get("author_fb_id") != admin["fb_id"]:
        where = "is on the Page" if post["visible"] else "is on the Page as a hidden test post"
        boosted = {"failed": " The boost did not start: " + boost.get("error", "")}.get(boost["status"], " The boost has started.") if boost else ""
        _tell(post["author_fb_id"], {"title": "Post approved", "body": f"{admin.get('name', 'An admin')} approved your post. It {where}.{boosted}",
                                     "url": f"/#/posts/{post['id']}", "tag": f"post-{post['id']}"}, store, send)
    return 200, _view(post)


def reject(post_id: str, body: dict, admin: dict, store: Store, send=None) -> tuple[int, dict]:
    post = store.post(post_id)
    if not post:
        return 404, {"error": "not found"}
    post = _public(post)
    if post.get("status") not in ("pending", "failed"):
        return 400, {"error": "This post is not waiting for approval"}
    post.update(status="rejected", note=str(body.get("note") or "")[:500], decided_by=admin.get("name", ""), decided_at=now_iso())
    for b in post.get("boosts") or []:
        if b.get("status") == "pending":
            b.update(status="rejected", decided_by=admin.get("name", ""), decided_at=now_iso())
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


# -- boosts (adverts) ------------------------------------------------------------------

def _token() -> str:
    return secret().get("posts_page_token", "")


def allowance(member: dict) -> dict | None:
    """A user's advert limit: {"limit", "used", "left"} in pence; None for admins (no limit)."""
    if _is_admin(member):
        return None
    limit = int(member.get("ad_limit_pence") or AD_LIMIT_PENCE)
    used = int(member.get("ad_used_pence") or 0)
    return {"limit": limit, "used": used, "left": max(0, limit - used)}


def _over_limit(member: dict, boost: dict, store: Store) -> str:
    """Why this boost would go over the asker's limit; "" if it fits."""
    payer = _public(store.member(boost.get("requested_by_fb_id") or member["fb_id"])) or member
    room = allowance(payer)
    if room is None or boost["total_pence"] <= room["left"]:
        return ""
    if room["left"] < ads.MIN_DAILY_PENCE:
        return f"Your £{room['limit'] / 100:.0f} advert limit is used up. Pay Jess, Carmen or Danny and they will reset it."
    return f"That is over your limit: £{room['left'] / 100:.2f} left of £{room['limit'] / 100:.0f}. Lower the budget, or pay and ask for a reset."


def _charge(fb_id: str, pence: int, store: Store, send=None) -> None:
    """Add (or with a negative amount, give back) advert spend on a user's limit."""
    member = _public(store.member(fb_id))
    if not member or _is_admin(member):
        return
    before = allowance(member)
    member["ad_used_pence"] = max(0, int(member.get("ad_used_pence") or 0) + pence)
    store.put_member(member)
    after = allowance(member)
    if pence > 0 and before["left"] >= ads.MIN_DAILY_PENCE > after["left"]:
        payload = {"title": f"{member.get('name', 'Someone')} has used her advert limit",
                   "body": f"£{after['used'] / 100:.2f} of £{after['limit'] / 100:.0f}. Reset it on the Team page once she has paid.",
                   "url": "/#/team", "tag": f"limit-{fb_id}"}
        _tell_admins({}, store, send, payload)


def _new_boost(spec, member: dict) -> dict:
    return {**ads.plan(spec), "id": secrets.token_urlsafe(8), "status": "pending",
            "requested_by": member.get("name", ""), "requested_by_fb_id": member["fb_id"], "created_at": now_iso()}


def _find_boost(post: dict, boost_id: str) -> dict | None:
    return next((b for b in post.get("boosts") or [] if b.get("id") == boost_id), None)


def _launch(post: dict, boost: dict, actor: dict, store: Store, http=None, send=None) -> None:
    """Start the advert for a published or hidden post; the outcome is kept on the boost.
    The asker's limit is checked again and charged only once Meta has taken it."""
    boost.update(started_by=actor.get("name", ""), decided_at=now_iso())
    boost.pop("error", None)
    over = _over_limit(actor, boost, store)
    if over:
        boost.update(status="failed", error=over)
        store.put_post(post)
        return
    name = f"TLG app: {boost.get('requested_by') or 'team'} {post.get('created_at', '')[:10]} {(post.get('text') or 'photos')[:40]}"
    try:
        boost.update(ads.launch(_token(), boost, post["fb_post_id"], name, http))
        boost["status"] = "review"
        boost["charged_pence"] = boost["total_pence"]
        log.info("Boost %s on post %s started (%s)", boost["id"], post["id"], ads.summary(boost))
    except ads.AdError as exc:
        boost.update(status="failed", error=str(exc))
        log.warning("Boost %s on post %s failed: %s", boost["id"], post["id"], exc)
    store.put_post(post)
    if boost.get("charged_pence"):
        _charge(boost["requested_by_fb_id"], boost["charged_pence"], store, send)


def boost(post_id: str, body: dict, member: dict, store: Store, http=None, send=None) -> tuple[int, dict]:
    """Boost a post that is on Facebook (or boost it again)."""
    post = store.post(post_id)
    if not post or not (_is_admin(member) or _mine(post, member)):
        return 404, {"error": "not found"}
    post = _public(post)
    if post.get("status") not in ("published", "hidden") or not post.get("fb_post_id"):
        return 400, {"error": "Only a post that is on Facebook can be boosted"}
    try:
        new = _new_boost(body, member)
    except ads.AdError as exc:
        return 400, {"error": str(exc)}
    over = _over_limit(member, new, store)
    if over:
        return 400, {"error": over}
    post.setdefault("boosts", []).append(new)
    _launch(post, new, member, store, http, send)
    return (502 if new["status"] == "failed" else 200), _view(post)


def _may_handle(b: dict, member: dict) -> bool:
    return _is_admin(member) or b.get("requested_by_fb_id") == member["fb_id"]


def retry_boost(post_id: str, boost_id: str, member: dict, store: Store, http=None, send=None) -> tuple[int, dict]:
    post = store.post(post_id)
    if not post:
        return 404, {"error": "not found"}
    post = _public(post)
    b = _find_boost(post, boost_id)
    if not b or not _may_handle(b, member):
        return 404, {"error": "not found"}
    if b.get("status") != "failed" or post.get("status") not in ("published", "hidden"):
        return 400, {"error": "This boost cannot be tried again"}
    _launch(post, b, member, store, http, send)
    return (502 if b["status"] == "failed" else 200), _view(post)


def stop_boost(post_id: str, boost_id: str, member: dict, store: Store, http=None) -> tuple[int, dict]:
    """End an advert early; what Meta did not spend goes back on the asker's limit."""
    post = store.post(post_id)
    if not post:
        return 404, {"error": "not found"}
    post = _public(post)
    b = _find_boost(post, boost_id)
    if not b or not _may_handle(b, member):
        return 404, {"error": "not found"}
    if b.get("status") not in LIVE or not b.get("campaign_id"):
        return 400, {"error": "This boost is not running"}
    try:
        ads.stop(_token(), b, http)
    except ads.AdError as exc:
        return 502, {"error": f"Facebook said: {exc}"}
    _refresh_one(b, http, force=True)
    b.update(status="stopped", stopped_by=member.get("name", ""), stopped_at=now_iso())
    spent = int(round(float((b.get("results") or {}).get("spend") or 0) * 100))
    back = max(0, int(b.get("charged_pence") or 0) - spent)
    if back:
        b["charged_pence"] = int(b["charged_pence"]) - back
        b["given_back_pence"] = back
    store.put_post(post)
    if back:
        _charge(b["requested_by_fb_id"], -back, store)
    log.info("Boost %s on post %s stopped by %s; %sp given back", boost_id, post_id, member.get("name"), back)
    return 200, _view(post)


def reset_limit(fb_id: str, admin: dict, store: Store) -> tuple[int, dict]:
    """She has paid: her advert spend goes back to nothing; the reset is recorded."""
    member = store.member(fb_id)
    if not member:
        return 404, {"error": "no such person"}
    member = _public(member)
    if _is_admin(member):
        return 400, {"error": "Admins have no advert limit"}
    paid = int(member.get("ad_used_pence") or 0)
    resets = (member.get("ad_resets") or [])[-19:]
    resets.append({"by": admin.get("name", ""), "at": now_iso(), "paid_pence": paid})
    member.update(ad_used_pence=0, ad_resets=resets)
    store.put_member(member)
    log.info("%s reset %s's advert limit (had used %sp)", admin.get("name"), member.get("name"), paid)
    return 200, {"fb_id": fb_id, "ad": allowance(member), "ad_resets": resets}


def _refresh_one(b: dict, http=None, force=False) -> bool:
    if not b.get("ad_id"):
        return False
    checked = b.get("checked_at", "")
    if not force and checked and (datetime.now(timezone.utc) - datetime.fromisoformat(checked)).total_seconds() < REFRESH_SECONDS:
        return False
    try:
        b.update(ads.refresh(_token(), b, http))
    except ads.AdError as exc:
        log.warning("Could not read boost %s from Meta: %s", b.get("id"), exc)
        return False
    b["checked_at"] = now_iso()
    return True


def _refresh_boosts(post: dict, http=None) -> bool:
    """Bring live boosts (and ones that ended in the last two days) up to date."""
    changed = False
    for b in post.get("boosts") or []:
        recent = b.get("ends_at") and datetime.fromisoformat(b["ends_at"]) > datetime.now(timezone.utc) - timedelta(days=2)
        if b.get("status") in LIVE or (b.get("status") in ("finished", "stopped") and recent):
            changed |= _refresh_one(b, http)
    return changed


def ad_search(query: dict, http=None) -> tuple[int, dict]:
    try:
        return 200, {"results": ads.search(_token(), query.get("kind", ""), query.get("q", ""), http)}
    except ads.AdError as exc:
        return 502, {"error": f"Facebook said: {exc}"}


def ad_estimate(body: dict, http=None) -> tuple[int, dict]:
    try:
        b = ads.plan(body)
    except ads.AdError as exc:
        return 400, {"error": str(exc)}
    try:
        return 200, {**ads.estimate(_token(), b, http), "daily_pence": b["daily_pence"]}
    except ads.AdError as exc:
        return 502, {"error": f"Facebook said: {exc}"}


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


def _tell_admins(post: dict, store: Store, send=None, payload: dict | None = None) -> None:
    preview = (post.get("text") or "Photos").replace("\n", " ")
    issue = ((post.get("check") or {}).get("issues") or [{}])[0].get("what", "")
    payload = payload or {"title": f"Approval needed: {post.get('author_name') or 'the team'}'s post",
                          "body": (issue or preview)[:120], "url": f"/#/posts/{post['id']}", "tag": f"post-{post['id']}"}
    payload.setdefault("approvals", waiting_count(store))
    for m in store.members():
        if m.get("role") == "admin" and m.get("status") == "active":
            _tell(m["fb_id"], payload, store, send)
