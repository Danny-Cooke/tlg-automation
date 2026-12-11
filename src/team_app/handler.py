"""Team app API. HTTP API (payload 2.0), one route `ANY /api/{proxy+}`, reached
through the site's own CloudFront so the session cookie is first-party.

    GET  /api/auth/login            redirect to Facebook's login dialog
    GET  /api/auth/callback         Facebook comes back here; session cookie, redirect into the app
    POST /api/auth/logout
    GET  /api/me                    who I am, my role and status, my categories, the category list
    PUT  /api/me/preferences        {"categories": ["area:hair", "kind:complaint", ...]}
    GET  /api/escalations           newest first; ?mine=1 only my categories; ?before=<cursor>
    GET  /api/escalations/{id}
    GET  /api/push/key              the VAPID public key for the browser's subscribe call
    POST /api/push/subscribe        {"subscription": {...}, "device": "..."}
    POST /api/push/unsubscribe      {"endpoint": "..."}
    POST /api/push/test             a test notification to my own devices
    GET  /api/team                  admins: everyone who has signed in
    POST /api/team/{fb_id}          admins: {"role": "admin"|"user"} and/or {"status": "active"|"removed"}
    /api/media, /api/posts...       posts with photos, the AI writer, approvals, boosts: see posts.py
    /api/ads/search, /api/ads/estimate   advert targeting help: see posts.py, ads.py

Who gets in: the first person ever to sign in becomes an admin (the owner,
straight after the first deploy); everyone after that waits as "pending"
until an admin lets them in and gives them a role. Removed people cannot
sign in again until an admin restores them.

Every request that changes something must carry `x-tlg-team: 1`. A browser
will not send a custom header to another site without a CORS preflight this
API never answers, so a cross-site form cannot act with the cookie.
"""
from __future__ import annotations

import json
import logging
import os
import secrets
import time
from urllib.parse import quote

from . import auth, categories, media, posts, push
from .config import secret, site_url
from .store import SESSION_DAYS, Store, now_iso

log = logging.getLogger("team_app")
log.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

SESSION_COOKIE = "tlg_team_session"
STATE_COOKIE = "tlg_team_state"
CSRF_HEADER = "x-tlg-team"
ROLES = ("admin", "user")
PAGE = 50
PRIVATE = {"PK", "SK", "GSI1PK", "GSI1SK", "ttl"}
REPLAY_SECONDS = 120  # how long a swapped sign-in code may come back (callback)


def _json(status: int, body, cookies: list[str] | None = None) -> dict:
    out = {"statusCode": status, "headers": {"content-type": "application/json", "cache-control": "no-store"},
           "body": json.dumps(body, default=_plain)}
    if cookies:
        out["cookies"] = cookies
    return out


def _plain(value):
    try:
        return int(value) if value == int(value) else float(value)  # DynamoDB Decimal
    except (TypeError, ValueError):
        return str(value)


def _redirect(location: str, cookies: list[str] | None = None) -> dict:
    out = {"statusCode": 302, "headers": {"location": location, "cache-control": "no-store"}, "body": ""}
    if cookies:
        out["cookies"] = cookies
    return out


def _cookie(name: str, value: str, *, max_age: int, path: str = "/api") -> str:
    return f"{name}={value}; Path={path}; Max-Age={max_age}; HttpOnly; Secure; SameSite=Lax"


def _read_cookie(event: dict, name: str) -> str:
    for raw in event.get("cookies") or []:
        key, _, value = raw.strip().partition("=")
        if key == name:
            return value
    return ""


def _body(event: dict) -> dict:
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        import base64

        raw = base64.b64decode(raw).decode()
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _public(item: dict | None) -> dict | None:
    return None if item is None else {k: v for k, v in item.items() if k not in PRIVATE}


def lambda_handler(event: dict, context=None, store: Store | None = None, http=None, send=None, wait=None,
                   bucket=None, invoke=None, writer_client=None) -> dict:
    store = store or Store()
    if event.get("tlg_job") == "suggest":  # the AI writer, invoked by this function itself (posts.start_suggest)
        posts.run_suggest(str(event.get("job_id", "")), store, bucket or media.Bucket(), client=writer_client)
        return {"ok": True}
    if event.get("tlg_job") == "check":  # the content checker, invoked the same way (posts.start_check)
        posts.run_check(str(event.get("job_id", "")), store, bucket or media.Bucket(), client=writer_client)
        return {"ok": True}
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = (event.get("rawPath") or "/").rstrip("/") or "/"
    deps = {"bucket": bucket, "invoke": invoke or _self_invoke(context)}
    try:
        return route(event, method, path, store, http, send, wait, deps)
    except Exception:  # noqa: BLE001 - one bad request must not leak a stack trace
        log.exception("Request failed: %s %s", method, path)
        return _json(500, {"error": "something went wrong"})


def _self_invoke(context):
    """Start a background run of this same function (the AI writer outlasts the API's 30 s)."""
    def invoke(payload: dict) -> None:
        import boto3

        name = getattr(context, "invoked_function_arn", "") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME", "")
        boto3.client("lambda").invoke(FunctionName=name, InvocationType="Event", Payload=json.dumps(payload).encode())
    return invoke


def route(event, method, path, store, http, send, wait=None, deps=None):
    deps = deps or {}
    if path == "/api/auth/login" and method == "GET":
        return login()
    if path == "/api/auth/callback" and method == "GET":
        return callback(event, store, http, wait)

    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    if method != "GET" and headers.get(CSRF_HEADER) != "1":
        return _json(403, {"error": "missing header"})

    token = _read_cookie(event, SESSION_COOKIE)
    fb_id = store.session(token)
    member = store.member(fb_id) if fb_id else None
    if member is None:
        return _json(401, {"error": "not signed in"})

    if path == "/api/auth/logout" and method == "POST":
        store.end_session(token)
        return _json(200, {"ok": True}, cookies=[_cookie(SESSION_COOKIE, "", max_age=0)])
    if path == "/api/me" and method == "GET":
        return _json(200, me(member, store))
    if member.get("status") != "active":
        return _json(403, {"error": "waiting for an admin", "status": member.get("status")})

    if path == "/api/me/preferences" and method == "PUT":
        member["categories"] = categories.clean(_body(event).get("categories"))
        store.put_member(_public(member))
        return _json(200, me(member))
    if path == "/api/escalations" and method == "GET":
        return list_escalations(event, member, store)
    if path.startswith("/api/escalations/") and method == "GET":
        esc = store.escalation(path.rsplit("/", 1)[1])
        return _json(200, _public(esc)) if esc else _json(404, {"error": "not found"})
    if path == "/api/push/key" and method == "GET":
        return _json(200, {"key": secret().get("vapid_public_key", "")})
    if path == "/api/push/subscribe" and method == "POST":
        body = _body(event)
        sub = body.get("subscription") or {}
        if not str(sub.get("endpoint", "")).startswith("https://") or not (sub.get("keys") or {}).get("p256dh"):
            return _json(400, {"error": "not a push subscription"})
        store.save_subscription(member["fb_id"], {"endpoint": sub["endpoint"], "keys": sub["keys"]}, str(body.get("device", "")))
        return _json(200, {"ok": True})
    if path == "/api/push/unsubscribe" and method == "POST":
        store.delete_subscription(member["fb_id"], str(_body(event).get("endpoint", "")))
        return _json(200, {"ok": True})
    if path == "/api/push/test" and method == "POST":
        return test_push(member, store, send)

    if path == "/api/media" or path.startswith("/api/posts") or path.startswith("/api/ads/"):
        return post_routes(event, method, path, member, store, http, send, deps)

    if path == "/api/team" and method == "GET":
        if member.get("role") != "admin":
            return _json(403, {"error": "admins only"})
        return _json(200, {"members": [_member_view(m) for m in store.members()]})
    if path.startswith("/api/team/") and path.endswith("/ad-reset") and method == "POST":
        if member.get("role") != "admin":
            return _json(403, {"error": "admins only"})
        return _json(*posts.reset_limit(path.split("/")[3], member, store))
    if path.startswith("/api/team/") and method == "POST":
        if member.get("role") != "admin":
            return _json(403, {"error": "admins only"})
        return update_member(path.rsplit("/", 1)[1], _body(event), member, store)

    return _json(404, {"error": "no such route"})


def post_routes(event, method, path, member, store, http, send, deps) -> dict:
    bucket = deps.get("bucket") or media.Bucket()
    admin = member.get("role") == "admin"
    parts = path.split("/")[3:]  # after /api/posts
    if path == "/api/media" and method == "POST":
        return _json(*posts.upload(_body(event), member, store, bucket))
    if path == "/api/ads/search" and method == "GET":
        return _json(*posts.ad_search(event.get("queryStringParameters") or {}, http))
    if path == "/api/ads/estimate" and method == "POST":
        return _json(*posts.ad_estimate(_body(event), http))
    if path == "/api/posts" and method == "GET":
        return _json(*posts.list_posts(event.get("queryStringParameters") or {}, member, store))
    if path == "/api/posts" and method == "POST":
        return _json(*posts.create(_body(event), member, store, bucket, http, send))
    if parts == ["check"] and method == "POST":
        return _json(*posts.start_check(_body(event), member, store, deps["invoke"]))
    if len(parts) == 2 and parts[0] == "check" and method == "GET":
        return _json(*posts.get_check(parts[1], member, store))
    if parts == ["suggest"] and method == "POST":
        return _json(*posts.start_suggest(_body(event), member, store, deps["invoke"]))
    if len(parts) == 2 and parts[0] == "suggest" and method == "GET":
        return _json(*posts.get_suggest(parts[1], member, store))
    if len(parts) == 1 and method == "GET":
        return _json(*posts.get_post(parts[0], member, store, http))
    if parts[1:] == ["boost"] and method == "POST":
        return _json(*posts.boost(parts[0], _body(event), member, store, http, send))
    if len(parts) == 4 and parts[1] == "boosts" and method == "POST" and parts[3] in ("retry", "stop"):
        if parts[3] == "retry":
            return _json(*posts.retry_boost(parts[0], parts[2], member, store, http, send))
        return _json(*posts.stop_boost(parts[0], parts[2], member, store, http))
    if len(parts) == 2 and method == "POST" and parts[1] in ("approve", "reject", "visible"):
        if not admin:
            return _json(403, {"error": "admins only"})
        if parts[1] == "approve":
            return _json(*posts.approve(parts[0], _body(event), member, store, bucket, http, send))
        if parts[1] == "reject":
            return _json(*posts.reject(parts[0], _body(event), member, store, send))
        return _json(*posts.make_visible(parts[0], member, store, http))
    return _json(404, {"error": "no such route"})


# -- sign-in ---------------------------------------------------------------

def login() -> dict:
    keys = secret()
    site = site_url()
    if not keys.get("meta_app_id") or not site:
        return _redirect("/#/login?error=" + quote("Sign-in is not set up yet"))
    state = secrets.token_urlsafe(24)
    url = auth.dialog_url(app_id=keys["meta_app_id"], site=site, state=state, config_id=keys.get("meta_login_config_id", ""))
    return _redirect(url, cookies=[_cookie(STATE_COOKIE, state, max_age=600, path="/api/auth")])


def callback(event: dict, store: Store, http=None, wait=None) -> dict:
    """Facebook's redirect back. On phones the same redirect often arrives twice
    (Facebook's page opens in an overlay or the Facebook app, then the link is
    handed to the browser or home-screen app again), and Facebook refuses a code
    the second time ("This authorization code has been used", seen 2026-12-10).
    So a swapped code is remembered for REPLAY_SECONDS, and a repeat of it signs
    the same person in again in whichever browser it lands in. The state check
    is skipped for a repeat: the second browser never had the state cookie, and
    the code itself is single-use from Facebook and short-lived here."""
    clear_state = _cookie(STATE_COOKIE, "", max_age=0, path="/api/auth")
    query = event.get("queryStringParameters") or {}
    if query.get("error"):
        return _redirect("/#/login?error=" + quote(query.get("error_description") or "Facebook sign-in was cancelled"), [clear_state])
    code = query.get("code") or ""
    repeat = store.take_code(code)
    if repeat:
        log.info("Repeat of a sign-in code; signing %s in again", repeat)
        return _finish_login(store, store.member(repeat), None, clear_state)
    expected = _read_cookie(event, STATE_COOKIE)
    if not expected or not secrets.compare_digest(expected, query.get("state") or ""):
        return _redirect("/#/login?error=" + quote("Sign-in expired, please try again"), [clear_state])
    keys = secret()
    try:
        person = auth.identify(code, app_id=keys.get("meta_app_id", ""),
                               app_secret=keys.get("meta_app_secret", ""), site=site_url(), http=http)
    except auth.LoginError as exc:
        if "has been used" in str(exc):
            # The other copy of this redirect got there first and may still be
            # finishing: give it a moment to record who the code was for.
            for _ in range(8):
                (wait or time.sleep)(0.5)
                repeat = store.take_code(code)
                if repeat:
                    log.info("Sign-in code used by the other copy of the redirect; signing %s in here too", repeat)
                    return _finish_login(store, store.member(repeat), None, clear_state)
        log.warning("Facebook sign-in failed: %s", exc)
        return _redirect("/#/login?error=" + quote(f"Facebook would not sign you in: {str(exc)[:120]}"), [clear_state])
    store.remember_code(code, person["id"], REPLAY_SECONDS)
    return _finish_login(store, store.member(person["id"]), person, clear_state)


def _finish_login(store: Store, member: dict | None, person: dict | None, clear_state: str) -> dict:
    """Session for a member; a first sign-in (person given, no member yet) creates them."""
    if member is None:
        if person is None:
            return _redirect("/#/login?error=" + quote("Sign-in expired, please try again"), [clear_state])
        first = store.claim_bootstrap(person["id"])
        member = {
            "fb_id": person["id"], "name": person["name"],
            "role": "admin" if first else "user",
            "status": "active" if first else "pending",
            "categories": list(categories.ALL_KEYS),
            "created_at": now_iso(),
        }
        log.info("New sign-in: %s (%s)", person["name"], "first admin" if first else "pending")
    member = _public(member)
    if member.get("status") == "removed":
        return _redirect("/#/login?error=" + quote("Your access to the TLG app has been removed"), [clear_state])
    if person:
        member["name"] = person["name"] or member.get("name", "")
    member["last_login"] = now_iso()
    store.put_member(member)
    token = store.create_session(member["fb_id"])
    return _redirect("/#/" if member["status"] == "active" else "/#/pending",
                     [clear_state, _cookie(SESSION_COOKIE, token, max_age=SESSION_DAYS * 86400)])


# -- the rest ----------------------------------------------------------------

def me(member: dict, store: Store | None = None) -> dict:
    return {
        "fb_id": member["fb_id"], "name": member.get("name", ""), "role": member.get("role", "user"),
        "status": member.get("status", "pending"), "categories": member.get("categories") or [],
        "catalogue": categories.catalogue(),
        "ad": posts.allowance(member),
        # Admins: how many posts wait for them (held by the checker, or refused by Facebook).
        "approvals": posts.waiting_count(store) if store is not None and member.get("role") == "admin" else 0,
    }


def list_escalations(event: dict, member: dict, store: Store) -> dict:
    query = event.get("queryStringParameters") or {}
    mine = query.get("mine") == "1"
    items, before, more = [], query.get("before", ""), False
    # Filtering "mine" happens after the read, so read a few pages to fill one.
    for _ in range(5):
        page = store.escalations(limit=PAGE, before=before)
        more = len(page) == PAGE
        for esc in page:
            if len(items) == PAGE:
                break
            if not mine or categories.matches(member.get("categories"), esc.get("area", ""), esc.get("kind", "")):
                items.append(_summary(esc))
            before = esc["GSI1SK"]
        else:
            if more and len(items) < PAGE:
                continue
        break
    # The cursor is the last escalation looked at, shown or not.
    cursor = before if (more or len(items) == PAGE) else ""
    return _json(200, {"escalations": items, "next": cursor})


def _summary(esc: dict) -> dict:
    keep = ("id", "received_at", "area", "kind", "categories", "channel", "client", "for", "reason", "latest")
    out = {k: esc.get(k, "") for k in keep}
    out["cursor"] = esc.get("GSI1SK", "")
    return out


def test_push(member: dict, store: Store, send=None) -> dict:
    keys = secret()
    subs = store.subscriptions(member["fb_id"])
    if not subs:
        return _json(400, {"error": "notifications are not switched on for this device"})
    sender = send or push.send
    sent = 0
    for sub in subs:
        try:
            sender(sub, {"title": "TLG", "body": "Notifications are working on this device.", "url": "/#/settings", "tag": "test"},
                   private_key=keys.get("vapid_private_key", ""), subject=push.subject())
            sent += 1
        except push.Gone:
            store.delete_subscription(member["fb_id"], sub.get("endpoint", ""))
        except Exception:  # noqa: BLE001
            log.exception("Test push failed")
    return _json(200, {"sent": sent})


def _member_view(m: dict) -> dict:
    out = {k: m.get(k, "") for k in ("fb_id", "name", "role", "status", "created_at", "last_login")}
    out["ad"] = posts.allowance(m)
    out["ad_last_reset"] = (m.get("ad_resets") or [None])[-1]
    return out


def update_member(fb_id: str, body: dict, admin: dict, store: Store) -> dict:
    target = store.member(fb_id)
    if target is None:
        return _json(404, {"error": "no such person"})
    target = _public(target)
    role, status = body.get("role"), body.get("status")
    if role is not None and role not in ROLES:
        return _json(400, {"error": "role must be admin or user"})
    if status is not None and status not in ("active", "removed"):
        return _json(400, {"error": "status must be active or removed"})
    if fb_id == admin["fb_id"] and (role == "user" or status == "removed"):
        return _json(400, {"error": "you cannot take away your own admin access"})
    if role:
        target["role"] = role
    if status:
        target["status"] = status
    target["updated_by"] = admin.get("name", admin["fb_id"])
    target["updated_at"] = now_iso()
    store.put_member(target)
    log.info("%s set %s to role=%s status=%s", admin.get("name"), target.get("name"), target.get("role"), target.get("status"))
    return _json(200, _member_view(target))
