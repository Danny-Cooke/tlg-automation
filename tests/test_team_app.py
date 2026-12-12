"""Team app (plan job 22): categories, the SNS subscriber, web push, sign-in and the API."""
import importlib.util
import json
from pathlib import Path

import pytest

from bot import brain, escalation
from bot.state import Conversation
from team_app import ads, auth, categories, facebook, handler, ingest, posts, push, writer
from team_app import config as team_config

_spec = importlib.util.spec_from_file_location("team_app_setup", Path(__file__).resolve().parent.parent / "scripts" / "team_app_setup.py")
setup = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(setup)


# -- fakes -------------------------------------------------------------------

class FakeStore:
    """In-memory stand-in with the same methods as team_app.store.Store."""

    def __init__(self):
        self.members_by_id, self.sessions, self.subs, self.escs = {}, {}, {}, {}
        self.bootstrapped = None

    def member(self, fb_id):
        m = self.members_by_id.get(fb_id)
        return dict(m) if m else None

    def members(self):
        return [dict(m) for m in self.members_by_id.values()]

    def put_member(self, member):
        self.members_by_id[member["fb_id"]] = dict(member)
        return member

    def claim_bootstrap(self, fb_id):
        if self.bootstrapped:
            return False
        self.bootstrapped = fb_id
        return True

    def remember_code(self, code, fb_id, seconds):
        self.codes = getattr(self, "codes", {})
        self.codes[code] = fb_id

    def take_code(self, code):
        return getattr(self, "codes", {}).pop(code, None)

    def create_session(self, fb_id):
        token = f"tok-{fb_id}-{len(self.sessions)}"
        self.sessions[token] = fb_id
        return token

    def session(self, token):
        return self.sessions.get(token)

    def end_session(self, token):
        self.sessions.pop(token, None)

    def save_subscription(self, fb_id, sub, device=""):
        self.subs.setdefault(fb_id, {})[sub["endpoint"]] = sub

    def delete_subscription(self, fb_id, endpoint):
        self.subs.get(fb_id, {}).pop(endpoint, None)

    def subscriptions(self, fb_id):
        return list(self.subs.get(fb_id, {}).values())

    def put_escalation(self, esc):
        self.escs[esc["id"]] = {**esc, "GSI1SK": f"{esc['received_at']}#{esc['id']}"}

    def escalation(self, esc_id):
        return self.escs.get(esc_id)

    def escalations(self, limit=50, before=""):
        items = sorted(self.escs.values(), key=lambda e: e["GSI1SK"], reverse=True)
        if before:
            items = [e for e in items if e["GSI1SK"] < before]
        return items[:limit]

    # stage 2
    def put_post(self, post):
        self.__dict__.setdefault("post_items", {})[post["id"]] = {**post, "GSI1SK": f"{post['created_at']}#{post['id']}"}

    def post(self, post_id):
        p = self.__dict__.get("post_items", {}).get(post_id)
        return dict(p) if p else None

    def posts(self, limit=50, before=""):
        items = sorted(self.__dict__.get("post_items", {}).values(), key=lambda p: p["GSI1SK"], reverse=True)
        if before:
            items = [p for p in items if p["GSI1SK"] < before]
        return [dict(p) for p in items[:limit]]

    def put_media(self, rec):
        self.__dict__.setdefault("media_items", {})[rec["id"]] = dict(rec)

    def media(self, media_id):
        return self.__dict__.get("media_items", {}).get(media_id)

    def put_job(self, job):
        self.__dict__.setdefault("jobs", {})[job["id"]] = dict(job)

    def job(self, job_id):
        j = self.__dict__.get("jobs", {}).get(job_id)
        return dict(j) if j else None


class Resp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body
        self.content = json.dumps(body).encode()
        self.text = json.dumps(body)

    def json(self):
        return self._body


class FakeGraph:
    def __init__(self, person):
        self.person, self.calls = person, []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        if url.endswith("/oauth/access_token"):
            if params["code"] == "used":
                return Resp(400, {"error": {"message": "This authorization code has been used."}})
            return Resp(200, {"access_token": "user-token"}) if params["code"].startswith("good") else Resp(400, {"error": {"message": "bad code"}})
        return Resp(200, self.person)


SECRET = {"meta_app_id": "123", "meta_app_secret": "shh", "vapid_private_key": "", "vapid_public_key": "PUB"}


@pytest.fixture(autouse=True)
def _config(monkeypatch):
    monkeypatch.setattr(team_config, "secret", lambda: SECRET)
    monkeypatch.setattr(handler, "secret", lambda: SECRET)
    monkeypatch.setattr(ingest, "secret", lambda: {**SECRET, "vapid_private_key": "KEY"})
    monkeypatch.setattr(handler, "site_url", lambda: "https://team.example")


def request(method, path, *, cookie="", body=None, query=None, csrf=True):
    event = {"requestContext": {"http": {"method": method}}, "rawPath": path, "headers": {}}
    if cookie:
        event["cookies"] = [f"{handler.SESSION_COOKIE}={cookie}"]
    if body is not None:
        event["body"] = json.dumps(body)
    if query:
        event["queryStringParameters"] = query
    if csrf and method != "GET":
        event["headers"]["x-tlg-team"] = "1"
    return event


def sign_in(store, person, http=None):
    """Run the real login + callback; returns (response, session token)."""
    start = handler.lambda_handler(request("GET", "/api/auth/login"), store=store)
    state = start["cookies"][0].split(";")[0].split("=", 1)[1]
    code = "good" if not getattr(store, "codes_used", 0) else f"good-{store.codes_used}"  # Facebook codes are unique
    store.codes_used = getattr(store, "codes_used", 0) + 1
    event = request("GET", "/api/auth/callback", query={"code": code, "state": state})
    event["cookies"] = [f"{handler.STATE_COOKIE}={state}"]
    out = handler.lambda_handler(event, store=store, http=http or FakeGraph(person))
    token = ""
    for c in out.get("cookies", []):
        if c.startswith(handler.SESSION_COOKIE + "=") and "Max-Age=0" not in c:
            token = c.split(";")[0].split("=", 1)[1]
    return out, token


def body(resp):
    return json.loads(resp["body"])


# -- categories --------------------------------------------------------------

def test_categories_are_the_bots_own_areas_and_kinds():
    assert set(categories.AREA_KEYS) == {a for a in brain.AREAS if a}
    assert set(categories.KIND_KEYS) | categories.EXCLUDED_KINDS - {"shadow draft"} == {k for k in brain.ESCALATION_KINDS if k}
    assert dict(categories.AREAS)["beauty"] == "Lashes & beauty"  # lashes are beauty (user, 2026-12-10)


def test_a_category_matches_by_area_or_kind():
    assert categories.matches(["area:hair"], "hair", "booking")
    assert categories.matches(["kind:complaint"], "nails", "complaint")
    assert not categories.matches(["area:hair"], "nails", "complaint")
    assert categories.matches(["area:general"], "", "")  # no area counts as general
    assert categories.clean(["kind:quote", "nonsense", "area:nails"]) == ["area:nails", "kind:quote"]


# -- the SNS subscriber ---------------------------------------------------------

def bot_alert(area="hair", kind="complaint", subject=None):
    """What the bot really publishes: escalation.format_alert plus its attributes."""
    convo = Conversation(sender_id="psid1", channel="instagram", client_name="Amy Client")
    convo.history = [{"role": "user", "content": "Hi, my colour has gone brassy", "at": 1},
                     {"role": "assistant", "content": "Oh no lovely, let me get Lori-Dee for you x", "at": 2}]
    subj, text = escalation.format_alert(convo, "Unhappy with colour", "It's gone orange\nand patchy", "page1", "lori-dee")
    attrs = {"channel": {"Type": "String", "Value": "instagram"}, "sender_id": {"Type": "String", "Value": "psid1"}}
    if area:
        attrs["area"] = {"Type": "String", "Value": area}
    if kind:
        attrs["kind"] = {"Type": "String", "Value": kind}
    return {"Sns": {"MessageId": "m-1", "Timestamp": "2026-12-10T10:00:00.000Z", "Subject": subject or subj,
                    "Message": text, "MessageAttributes": attrs}}


def test_a_bot_hand_over_becomes_an_escalation():
    esc = ingest.from_sns(bot_alert())
    assert esc["id"] == "m-1" and esc["area"] == "hair" and esc["kind"] == "complaint"
    assert esc["categories"] == ["area:hair", "kind:complaint"]
    assert esc["client"] == "Amy Client" and esc["for"] == "Lori-Dee" and esc["reason"] == "Unhappy with colour"
    assert esc["latest"] == "It's gone orange\nand patchy"
    assert esc["inbox_url"].startswith("https://business.facebook.com/")
    assert [m["from"] for m in esc["thread"]] == ["client", "bot"]
    assert esc["channel"] == "instagram"


def test_bookings_spam_and_shadow_drafts_are_skipped():
    assert ingest.from_sns(bot_alert(subject="[TLG bot] Booked: Gel polish with Jess")) is None
    assert ingest.from_sns(bot_alert(kind="spam")) is None
    assert ingest.from_sns(bot_alert(kind="shadow draft")) is None
    assert ingest.from_sns(bot_alert(area="", kind=""))["area"] == "general"


def test_pushes_go_only_to_active_people_whose_categories_match():
    store = FakeStore()
    store.put_member({"fb_id": "sophie", "name": "Sophie", "status": "active", "categories": ["area:hair"]})
    store.put_member({"fb_id": "jess", "name": "Jess", "status": "active", "categories": ["kind:complaint"]})
    store.put_member({"fb_id": "carmen", "name": "Carmen", "status": "active", "categories": ["area:nails"]})
    store.put_member({"fb_id": "new", "name": "New", "status": "pending", "categories": categories.ALL_KEYS})
    for who in ("sophie", "jess", "carmen", "new"):
        store.save_subscription(who, {"endpoint": f"https://push.example/{who}", "keys": {}})
    store.save_subscription("jess", {"endpoint": "https://push.example/jess-old-phone", "keys": {}})
    sent = []

    def send(sub, payload, **kw):
        if sub["endpoint"].endswith("old-phone"):
            raise push.Gone("410")
        sent.append((sub["endpoint"], payload))

    out = ingest.lambda_handler({"Records": [bot_alert()]}, store=store, send=send)
    assert out["escalations"][0] == {"id": "m-1", "sent": 2, "gone": 1, "failed": 0}
    assert sorted(e for e, _ in sent) == ["https://push.example/jess", "https://push.example/sophie"]
    assert "https://push.example/jess-old-phone" not in [s["endpoint"] for s in store.subscriptions("jess")]
    payload = sent[0][1]
    assert payload["title"] == "Hair · Complaints" and payload["url"] == "/#/e/m-1"
    assert payload["body"].startswith("Amy Client (Instagram): It's gone orange")
    assert "m-1" in store.escs


# -- web push ------------------------------------------------------------------

def _decrypt(body: bytes, ua_private, auth: bytes) -> bytes:
    """The browser's side of RFC 8291, to prove push.encrypt round-trips."""
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    salt, rs, idlen = body[:16], int.from_bytes(body[16:20], "big"), body[20]
    as_public = body[21:21 + idlen]
    ciphertext = body[21 + idlen:]
    assert rs == 4096
    ua_public = push._public_bytes(ua_private)
    shared = ua_private.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_public))
    ikm = push._hkdf(auth, shared, b"WebPush: info\x00" + ua_public + as_public, 32)
    cek = push._hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = push._hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    plain = AESGCM(cek).decrypt(nonce, ciphertext, None)
    assert plain.endswith(b"\x02")
    return plain[:-1]


def test_push_payload_encryption_round_trips():
    import os

    from cryptography.hazmat.primitives.asymmetric import ec

    ua = ec.generate_private_key(ec.SECP256R1())
    auth_secret = os.urandom(16)
    body = push.encrypt(b'{"title":"Hair"}', push.b64url(push._public_bytes(ua)), push.b64url(auth_secret))
    assert _decrypt(body, ua, auth_secret) == b'{"title":"Hair"}'


def test_vapid_header_is_a_valid_es256_jwt_for_the_push_service():
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature


    private, public = setup.vapid_pair()
    header = push.vapid_header("https://fcm.googleapis.com/fcm/send/abc", private, "https://team.example", now=1000)
    token = header.split("t=")[1].split(",")[0]
    assert header.endswith("k=" + public)
    head, claims, sig = token.split(".")
    assert json.loads(push.b64url_decode(claims)) == {"aud": "https://fcm.googleapis.com", "exp": 1000 + 12 * 3600, "sub": "https://team.example"}
    raw = push.b64url_decode(sig)
    key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), push.b64url_decode(public))
    key.verify(encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")),
               f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256()))  # raises if wrong


def test_send_reports_dead_subscriptions_and_failures():
    from cryptography.hazmat.primitives.asymmetric import ec


    private, _ = setup.vapid_pair()
    ua = ec.generate_private_key(ec.SECP256R1())
    sub = {"endpoint": "https://push.example/x", "keys": {"p256dh": push.b64url(push._public_bytes(ua)), "auth": push.b64url(b"0" * 16)}}

    class Http:
        def __init__(self, status):
            self.status, self.headers = status, None

        def post(self, url, data=None, headers=None, timeout=None):
            self.headers = headers
            return Resp(self.status, {})

    ok = Http(201)
    push.send(sub, {"title": "x"}, private_key=private, subject="https://team.example", http=ok)
    assert ok.headers["Content-Encoding"] == "aes128gcm" and ok.headers["Authorization"].startswith("vapid t=")
    with pytest.raises(push.Gone):
        push.send(sub, {"title": "x"}, private_key=private, subject="s", http=Http(410))
    with pytest.raises(push.PushError):
        push.send(sub, {"title": "x"}, private_key=private, subject="s", http=Http(500))


# -- sign-in -------------------------------------------------------------------

def test_login_redirects_to_facebook_with_a_state_cookie():
    out = handler.lambda_handler(request("GET", "/api/auth/login"), store=FakeStore())
    assert out["statusCode"] == 302
    loc = out["headers"]["location"]
    assert loc.startswith("https://www.facebook.com/") and "client_id=123" in loc and "scope=public_profile" in loc
    assert "redirect_uri=https%3A%2F%2Fteam.example%2Fapi%2Fauth%2Fcallback" in loc
    assert out["cookies"][0].startswith(handler.STATE_COOKIE + "=") and "HttpOnly" in out["cookies"][0]


def test_login_for_business_uses_the_config_id(monkeypatch):
    monkeypatch.setattr(handler, "secret", lambda: {**SECRET, "meta_login_config_id": "cfg9"})
    loc = handler.lambda_handler(request("GET", "/api/auth/login"), store=FakeStore())["headers"]["location"]
    assert "config_id=cfg9" in loc and "scope=" not in loc


def test_first_sign_in_is_the_admin_and_the_next_waits():
    store = FakeStore()
    out, token = sign_in(store, {"id": "danny", "name": "Danny Cooke"})
    assert out["headers"]["location"] == "/#/" and token
    me = body(handler.lambda_handler(request("GET", "/api/me", cookie=token), store=store))
    assert me["role"] == "admin" and me["status"] == "active" and me["categories"] == categories.ALL_KEYS

    out, token2 = sign_in(store, {"id": "lori", "name": "Lori-Dee"})
    assert out["headers"]["location"] == "/#/pending"
    assert body(handler.lambda_handler(request("GET", "/api/me", cookie=token2), store=store))["status"] == "pending"
    assert handler.lambda_handler(request("GET", "/api/escalations", cookie=token2), store=store)["statusCode"] == 403


def test_a_bad_state_or_code_does_not_sign_in():
    store = FakeStore()
    event = request("GET", "/api/auth/callback", query={"code": "good", "state": "forged"})
    event["cookies"] = [f"{handler.STATE_COOKIE}=real"]
    out = handler.lambda_handler(event, store=store, http=FakeGraph({"id": "x", "name": "X"}))
    assert "error=" in out["headers"]["location"] and not store.sessions

    start = handler.lambda_handler(request("GET", "/api/auth/login"), store=store)
    state = start["cookies"][0].split(";")[0].split("=", 1)[1]
    event = request("GET", "/api/auth/callback", query={"code": "bad", "state": state})
    event["cookies"] = [f"{handler.STATE_COOKIE}={state}"]
    out = handler.lambda_handler(event, store=store, http=FakeGraph({"id": "x", "name": "X"}))
    assert "error=" in out["headers"]["location"] and not store.sessions


def _callback(store, code, state=None, cookie_state=None, http=None, wait=None):
    event = request("GET", "/api/auth/callback", query={"code": code, "state": state or ""})
    if cookie_state:
        event["cookies"] = [f"{handler.STATE_COOKIE}={cookie_state}"]
    return handler.lambda_handler(event, store=store, http=http or FakeGraph({"id": "danny", "name": "Danny"}), wait=wait or (lambda s: None))


def _session_of(resp):
    return [c for c in resp.get("cookies", []) if c.startswith(handler.SESSION_COOKIE + "=") and "Max-Age=0" not in c]


def test_the_same_code_twice_signs_in_both_times():
    """Phones deliver Facebook's redirect twice; the second copy has no state cookie (2026-12-10)."""
    store = FakeStore()
    out, token = sign_in(store, {"id": "danny", "name": "Danny"})
    assert token and store.codes == {"good": "danny"}
    again = _callback(store, "good")  # second browser: no state cookie, same code
    assert again["headers"]["location"] == "/#/" and _session_of(again)
    third = _callback(store, "good")  # only once
    assert "error=" in third["headers"]["location"]


def test_a_used_code_waits_for_the_other_copy_to_finish():
    store = FakeStore()
    sign_in(store, {"id": "danny", "name": "Danny"})
    waited = []

    def wait(seconds):
        waited.append(seconds)
        if len(waited) == 2:  # the first copy records the code while this one waits
            store.remember_code("used", "danny", 120)

    out = _callback(store, "used", state="s", cookie_state="s", wait=wait)
    assert out["headers"]["location"] == "/#/" and _session_of(out) and len(waited) == 2


def test_a_used_code_nobody_recorded_shows_metas_reason():
    store = FakeStore()
    out = _callback(store, "used", state="s", cookie_state="s")
    assert "error=" in out["headers"]["location"] and "has%20been%20used" in out["headers"]["location"]
    assert not _session_of(out)


def test_removed_people_cannot_sign_back_in():
    store = FakeStore()
    sign_in(store, {"id": "danny", "name": "Danny"})
    store.put_member({"fb_id": "gone", "name": "Gone", "role": "user", "status": "removed"})
    out, token = sign_in(store, {"id": "gone", "name": "Gone"})
    assert "removed" in out["headers"]["location"] and not token


def test_graph_calls_carry_the_appsecret_proof():
    graph = FakeGraph({"id": "9", "name": "N"})
    assert auth.identify("good", app_id="1", app_secret="s", site="https://t", http=graph) == {"id": "9", "name": "N"}
    me_params = graph.calls[1][1]
    assert me_params["appsecret_proof"] == auth._proof("user-token", "s")


# -- the API -------------------------------------------------------------------

def test_changes_need_the_app_header_and_a_session():
    store = FakeStore()
    _, token = sign_in(store, {"id": "danny", "name": "Danny"})
    assert handler.lambda_handler(request("PUT", "/api/me/preferences", cookie=token, body={}, csrf=False), store=store)["statusCode"] == 403
    assert handler.lambda_handler(request("GET", "/api/me"), store=store)["statusCode"] == 401


def test_preferences_and_the_mine_filter():
    store = FakeStore()
    _, token = sign_in(store, {"id": "sophie", "name": "Sophie"})
    out = handler.lambda_handler(request("PUT", "/api/me/preferences", cookie=token, body={"categories": ["area:hair", "junk"]}), store=store)
    assert body(out)["categories"] == ["area:hair"]
    store.put_escalation({"id": "a", "received_at": "2026-12-10T10:00:00Z", "area": "hair", "kind": "booking"})
    store.put_escalation({"id": "b", "received_at": "2026-12-10T11:00:00Z", "area": "nails", "kind": "complaint"})
    mine = body(handler.lambda_handler(request("GET", "/api/escalations", cookie=token, query={"mine": "1"}), store=store))
    every = body(handler.lambda_handler(request("GET", "/api/escalations", cookie=token), store=store))
    assert [e["id"] for e in mine["escalations"]] == ["a"]
    assert [e["id"] for e in every["escalations"]] == ["b", "a"] and every["next"] == ""
    one = body(handler.lambda_handler(request("GET", "/api/escalations/a", cookie=token), store=store))
    assert one["id"] == "a" and "PK" not in one


def test_the_list_pages_with_a_cursor(monkeypatch):
    monkeypatch.setattr(handler, "PAGE", 2)
    store = FakeStore()
    _, token = sign_in(store, {"id": "jess", "name": "Jess"})
    for i in range(5):
        store.put_escalation({"id": f"e{i}", "received_at": f"2026-12-10T1{i}:00:00Z", "area": "nails", "kind": ""})
    seen, cursor = [], ""
    for _ in range(5):
        page = body(handler.lambda_handler(request("GET", "/api/escalations", cookie=token, query={"before": cursor} if cursor else None), store=store))
        seen += [e["id"] for e in page["escalations"]]
        cursor = page["next"]
        if not cursor:
            break
    assert seen == ["e4", "e3", "e2", "e1", "e0"]


def test_push_subscribe_and_test():
    store = FakeStore()
    _, token = sign_in(store, {"id": "jess", "name": "Jess"})
    bad = handler.lambda_handler(request("POST", "/api/push/subscribe", cookie=token, body={"subscription": {"endpoint": "http://x"}}), store=store)
    assert bad["statusCode"] == 400
    sub = {"endpoint": "https://push.example/j", "keys": {"p256dh": "P", "auth": "A"}}
    assert handler.lambda_handler(request("POST", "/api/push/subscribe", cookie=token, body={"subscription": sub}), store=store)["statusCode"] == 200
    sent = []
    out = handler.lambda_handler(request("POST", "/api/push/test", cookie=token), store=store, send=lambda s, p, **k: sent.append(p))
    assert body(out) == {"sent": 1} and sent[0]["tag"] == "test"
    assert body(handler.lambda_handler(request("GET", "/api/push/key", cookie=token), store=store)) == {"key": "PUB"}


def test_only_admins_manage_the_team_and_nobody_locks_themselves_out():
    store = FakeStore()
    _, admin = sign_in(store, {"id": "danny", "name": "Danny"})
    _, lori = sign_in(store, {"id": "lori", "name": "Lori-Dee"})
    assert handler.lambda_handler(request("GET", "/api/team", cookie=lori), store=store)["statusCode"] == 403
    team = body(handler.lambda_handler(request("GET", "/api/team", cookie=admin), store=store))["members"]
    assert {m["fb_id"]: m["status"] for m in team} == {"danny": "active", "lori": "pending"}
    out = handler.lambda_handler(request("POST", "/api/team/lori", cookie=admin, body={"status": "active", "role": "user"}), store=store)
    assert body(out)["status"] == "active"
    assert handler.lambda_handler(request("GET", "/api/escalations", cookie=lori), store=store)["statusCode"] == 200
    assert handler.lambda_handler(request("POST", "/api/team/lori", cookie=lori, body={"role": "admin"}), store=store)["statusCode"] == 403
    assert handler.lambda_handler(request("POST", "/api/team/danny", cookie=admin, body={"role": "user"}), store=store)["statusCode"] == 400
    assert handler.lambda_handler(request("POST", "/api/team/lori", cookie=admin, body={"role": "boss"}), store=store)["statusCode"] == 400


def test_logout_ends_the_session():
    store = FakeStore()
    _, token = sign_in(store, {"id": "danny", "name": "Danny"})
    out = handler.lambda_handler(request("POST", "/api/auth/logout", cookie=token), store=store)
    assert "Max-Age=0" in out["cookies"][0]
    assert handler.lambda_handler(request("GET", "/api/me", cookie=token), store=store)["statusCode"] == 401


# -- the setup script ------------------------------------------------------------

def test_setup_makes_push_keys_once_and_writes_meta_values():

    held, changed = setup.merge({}, {"META_APP_ID": "123", "META_APP_SECRET": "s"})
    assert held["meta_app_id"] == "123" and len(push.b64url_decode(held["vapid_public_key"])) == 65
    assert "web-push keys created" in changed
    again, changed = setup.merge(held, {})
    assert again == held and changed == []


# -- posts (stage 2) ----------------------------------------------------------------

JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"photo" * 10
JPEG_B64 = __import__("base64").b64encode(JPEG_BYTES).decode()


class FakeBucket:
    def __init__(self):
        self.objects = {}

    def put(self, media_id, data, content_type):
        self.objects[media_id] = data

    def get(self, media_id):
        return self.objects[media_id]


class FakeFacebook:
    """requests-like: records every Graph call; `fail` makes the feed post fail."""

    def __init__(self, fail=""):
        self.calls, self.fail, self.photos = [], fail, 0

    ad_status = "PENDING_REVIEW"
    ad_fail = ""

    def delete(self, url, params=None, timeout=None):
        self.calls.append(("DELETE", url, params))
        return Resp(200, {"success": True})

    def get(self, url, params=None, timeout=None):
        self.calls.append(("GET", url, params))
        if url.endswith("/targetingsearch"):
            return Resp(200, {"data": [{"id": "6003", "name": "Nail art (cosmetics)", "type": "interests", "audience_size_upper_bound": 5}]})
        if url.endswith("/search"):
            return Resp(200, {"data": [{"key": "817200", "name": "Telford", "type": "city", "region": "England"},
                                       {"key": "x", "name": "Somewhere", "type": "country"}]})
        if url.endswith("/delivery_estimate"):
            return Resp(200, {"data": [{"estimate_mau_lower_bound": 17500, "estimate_mau_upper_bound": 20600}]})
        if url.endswith("/insights"):
            return Resp(200, {"data": [{"spend": "3.21", "reach": "1500", "impressions": "2100", "clicks": "12", "inline_post_engagement": "40"}]})
        if url.endswith("/ad1"):
            return Resp(200, {"effective_status": self.ad_status})
        if params.get("fields") == "access_token":
            return Resp(200, {"access_token": "PAGE-TOKEN", "id": "page"})
        if params.get("fields") == "permalink_url":
            return Resp(200, {"permalink_url": "https://www.facebook.com/page/posts/1"})
        return Resp(404, {"error": {"message": "no"}})

    def post(self, url, data=None, files=None, timeout=None):
        self.calls.append(("POST", url, data, files))
        if url.endswith("/photos"):
            self.photos += 1
            return Resp(200, {"id": f"photo{self.photos}"})
        if url.endswith("/feed"):
            if self.fail:
                return Resp(400, {"error": {"message": self.fail}})
            return Resp(200, {"id": "page_post1"})
        for kind, new_id in (("/campaigns", "camp1"), ("/adsets", "set1"), ("/adcreatives", "cr1"), ("/ads", "ad1")):
            if url.endswith(kind):
                if self.ad_fail and kind == "/adsets":
                    return Resp(400, {"error": {"message": self.ad_fail}})
                return Resp(200, {"id": new_id})
        return Resp(200, {"success": True})

    def ad_calls(self, kind):
        return [c for c in self.calls if c[0] == "POST" and c[1].endswith(kind)]


POSTS_SECRET = {**SECRET, "posts_page_token": "SYSTEM-TOKEN", "posts_page_id": "page"}


@pytest.fixture
def team(monkeypatch):
    """Danny (admin) and Lori-Dee (user), signed in; Facebook and S3 faked."""
    monkeypatch.setattr(posts, "secret", lambda: POSTS_SECRET)
    facebook._page_tokens.clear()
    store = FakeStore()
    store.put_member({"fb_id": "danny", "name": "Danny", "role": "admin", "status": "active", "categories": []})
    store.put_member({"fb_id": "lori", "name": "Lori-Dee", "role": "user", "status": "active", "categories": []})
    pushes, jobs = [], []

    class Team:
        pass

    t = Team()
    t.store, t.bucket, t.fb, t.pushes, t.jobs = store, FakeBucket(), FakeFacebook(), pushes, jobs
    t.admin, t.user = store.create_session("danny"), store.create_session("lori")
    store.save_subscription("danny", {"endpoint": "https://push/danny"})
    store.save_subscription("lori", {"endpoint": "https://push/lori"})

    def call(method, path, who, payload=None, query=None, **kw):
        out = handler.lambda_handler(request(method, path, cookie=who, body=payload, query=query), store=store, http=t.fb,
                                     send=lambda sub, p, **k: pushes.append((sub["endpoint"], p)),
                                     bucket=t.bucket, invoke=jobs.append, **kw)
        return out["statusCode"], body(out)

    t.call = call

    def post_as(who, payload, verdict="ok", issues=None):
        """Check the post (the checker answers `verdict`), then post it with that check."""
        _, out = call("POST", "/api/posts/check", who, {"text": payload.get("text", ""), "media": payload.get("media", [])})
        job = jobs.pop()
        assert job == {"tlg_job": "check", "job_id": out["job"]}
        answer = {"verdict": verdict, "issues": issues if issues is not None else ([] if verdict == "ok" else [{"what": "A problem.", "fix": "Change it."}])}
        handler.lambda_handler(job, store=store, bucket=t.bucket, writer_client=FakeClaude(json.dumps(answer)))
        return call("POST", "/api/posts", who, {**payload, "check": out["job"]})

    t.post_as = post_as

    def approved(payload, verdict="ok"):
        """Lori-Dee's post, approved by Danny as she sent it."""
        _, post = post_as(t.user, payload, verdict)
        return call("POST", f"/api/posts/{post['id']}/approve", t.admin, {})

    t.approved = approved
    return t


def _photo(t, who):
    status, out = t.call("POST", "/api/media", who, {"data": "data:image/jpeg;base64," + JPEG_B64})
    assert status == 200 and out["url"] == f"/media/{out['id']}.jpg"
    return out["id"]


def test_photos_must_be_jpeg_or_png(team):
    assert team.call("POST", "/api/media", team.admin, {"data": "aGVsbG8="})[0] == 400
    assert team.call("POST", "/api/media", team.admin, {"data": "not base64!!"})[0] == 400
    media_id = _photo(team, team.admin)
    assert team.bucket.objects[media_id] == JPEG_BYTES and team.store.media(media_id)["owner"] == "danny"


def test_an_admin_posts_straight_away_hidden_by_default(team):
    media_id = _photo(team, team.admin)
    status, post = team.call("POST", "/api/posts", team.admin, {"text": "Frosted in pink!", "media": [media_id]})
    assert status == 200 and post["status"] == "hidden" and post["fb_post_id"] == "page_post1"
    assert post["permalink"].startswith("https://www.facebook.com/")
    photo = next(c for c in team.fb.calls if c[1].endswith("/photos"))
    feed = next(c for c in team.fb.calls if c[1].endswith("/feed"))
    assert photo[2]["published"] == "false" and photo[2]["access_token"] == "PAGE-TOKEN"
    assert feed[2]["published"] == "false" and json.loads(feed[2]["attached_media[0]"]) == {"media_fbid": "photo1"}
    assert feed[2]["message"] == "Frosted in pink!"
    assert team.pushes == []


def test_visible_on_publishes_to_the_public(team):
    status, post = team.call("POST", "/api/posts", team.admin, {"text": "Walk-ins welcome today!", "visible": True})
    feed = next(c for c in team.fb.calls if c[1].endswith("/feed"))
    assert status == 200 and post["status"] == "published" and feed[2]["published"] == "true"


def test_a_hidden_post_is_made_visible_not_posted_again(team):
    _, post = team.call("POST", "/api/posts", team.admin, {"text": "Test"})
    status, out = team.call("POST", f"/api/posts/{post['id']}/visible", team.admin)
    assert status == 200 and out["status"] == "published"
    assert ("POST", "https://graph.facebook.com/v21.0/page_post1", {"is_published": "true", "access_token": "PAGE-TOKEN"}, None) in team.fb.calls
    assert sum(1 for c in team.fb.calls if c[1].endswith("/feed")) == 1
    assert team.call("POST", f"/api/posts/{post['id']}/visible", team.admin)[0] == 400  # already visible


def test_every_users_post_waits_for_an_admin(team):
    media_id = _photo(team, team.user)
    # Without a check of exactly these words and photos, it is refused.
    assert "Check the post first" in team.call("POST", "/api/posts", team.user, {"text": "Ice!", "media": [media_id]})[1]["error"]
    status, post = team.post_as(team.user, {"text": "Ice, ice, baby!", "media": [media_id], "visible": True})
    assert status == 200 and post["status"] == "pending" and post["waiting"] and post["check"]["verdict"] == "ok"
    assert not any(c[1].endswith("/feed") for c in team.fb.calls)
    assert [e for e, _ in team.pushes] == ["https://push/danny"]
    assert team.pushes[0][1]["title"] == "Approval needed: Lori-Dee's post" and team.pushes[0][1]["body"] == "Ice, ice, baby!"
    assert team.call("POST", f"/api/posts/{post['id']}/approve", team.user)[0] == 403


def test_a_check_only_covers_what_it_looked_at(team):
    _, out = team.call("POST", "/api/posts/check", team.user, {"text": "One thing"})
    handler.lambda_handler(team.jobs.pop(), store=team.store, bucket=team.bucket,
                           writer_client=FakeClaude(json.dumps({"verdict": "ok", "issues": []})))
    status, err = team.call("POST", "/api/posts", team.user, {"text": "Another thing", "check": out["job"]})
    assert status == 400 and "changed" in err["error"]
    assert team.call("GET", f"/api/posts/check/{out['job']}", team.admin)[0] == 404  # Lori's check, not Danny's


def test_the_checker_reads_photos_and_text_and_stays_quiet_when_fine(team):
    media_id = _photo(team, team.user)
    _, out = team.call("POST", "/api/posts/check", team.user, {"text": "Like and share to win!", "media": [media_id]})
    claude = FakeClaude(json.dumps({"verdict": "ok", "issues": [{"what": "stray", "fix": "x"}]}))
    handler.lambda_handler(team.jobs.pop(), store=team.store, bucket=team.bucket, writer_client=claude)
    done = team.call("GET", f"/api/posts/check/{out['job']}", team.user)[1]
    assert done == {"status": "done", "verdict": "ok", "issues": [], "error": ""}  # "ok" never carries issues
    blocks = claude.requests[0]["messages"][0]["content"]
    assert blocks[0]["type"] == "image" and "Like and share to win!" in blocks[-1]["text"]
    assert "copyright" in claude.requests[0]["system"][0]["text"].lower()


def test_if_the_checker_is_down_the_post_is_still_sent(team):
    _, out = team.call("POST", "/api/posts/check", team.user, {"text": "Hello"})
    handler.lambda_handler(team.jobs.pop(), store=team.store, bucket=team.bucket, writer_client=FakeClaude(fail=True))
    status, post = team.call("POST", "/api/posts", team.user, {"text": "Hello", "check": out["job"]})
    assert status == 200 and post["status"] == "pending" and post["check"]["verdict"] == "unchecked"


def test_a_serious_finding_reaches_the_admin_and_only_advises_an_admin(team):
    media_id = _photo(team, team.user)
    issues = [{"what": "This photo looks like another salon's work.", "fix": "Use your own photo."}]
    status, post = team.post_as(team.user, {"text": "Ice!", "media": [media_id]}, verdict="serious", issues=issues)
    assert status == 200 and post["status"] == "pending" and post["waiting"]
    assert not any(c[1].endswith("/feed") for c in team.fb.calls)
    assert [e for e, _ in team.pushes] == ["https://push/danny"]
    assert "Lori-Dee" in team.pushes[0][1]["title"] and team.pushes[0][1]["body"] == issues[0]["what"]
    # An admin is only advised: the same finding does not hold Danny's post.
    status, mine = team.post_as(team.admin, {"text": "Ice!"}, verdict="serious", issues=issues)
    assert mine["status"] == "hidden"


def test_approving_a_held_post_posts_it_with_the_admins_edits(team):
    media_id = _photo(team, team.user)
    _, post = team.post_as(team.user, {"text": "draft", "media": [media_id]}, verdict="serious")
    team.pushes.clear()
    status, out = team.call("POST", f"/api/posts/{post['id']}/approve", team.admin, {"text": "Better words!", "visible": True})
    assert status == 200 and out["status"] == "published" and out["decided_by"] == "Danny"
    feed = next(c for c in team.fb.calls if c[1].endswith("/feed"))
    assert feed[2]["message"] == "Better words!" and feed[2]["published"] == "true"
    assert [e for e, _ in team.pushes] == ["https://push/lori"] and team.pushes[0][1]["title"] == "Post approved"
    assert team.call("POST", f"/api/posts/{post['id']}/approve", team.admin)[0] == 400  # not twice


def test_turning_a_held_post_down_keeps_the_note_and_tells_the_author(team):
    _, post = team.post_as(team.user, {"text": "draft"}, verdict="serious")
    team.pushes.clear()
    status, out = team.call("POST", f"/api/posts/{post['id']}/reject", team.admin, {"note": "Wrong photo"})
    assert status == 200 and out["status"] == "rejected" and out["note"] == "Wrong photo"
    assert team.pushes == [("https://push/lori", team.pushes[0][1])] and team.pushes[0][1]["body"] == "Wrong photo"


def test_everyone_sees_every_post(team):
    _, mine = team.call("POST", "/api/posts", team.admin, {"text": "Danny's"})
    _, hers = team.post_as(team.user, {"text": "Lori's"})
    for who in (team.user, team.admin):
        assert [p["id"] for p in team.call("GET", "/api/posts", who)[1]["posts"]] == [hers["id"], mine["id"]]
    assert team.call("GET", f"/api/posts/{mine['id']}", team.user)[0] == 200
    assert team.call("GET", "/api/posts/nope", team.user)[0] == 404


def test_someone_elses_photo_cannot_be_used(team):
    media_id = _photo(team, team.admin)
    status, out = team.call("POST", "/api/posts", team.user, {"text": "x", "media": [media_id]})
    assert status == 400 and "not found" in out["error"]


def test_a_facebook_refusal_is_kept_and_can_be_tried_again(team):
    team.fb.fail = "(#200) The user hasn't authorized the application to perform this action"
    status, out = team.call("POST", "/api/posts", team.admin, {"text": "Hello"})
    assert status == 502 and "Facebook said" in out["error"] and out["post"]["status"] == "failed"
    team.fb.fail = ""
    status, again = team.call("POST", f"/api/posts/{out['post']['id']}/approve", team.admin)
    assert status == 200 and again["status"] == "hidden" and "error" not in again


def test_a_post_needs_words_or_a_photo(team):
    assert team.call("POST", "/api/posts", team.admin, {"text": "  "})[0] == 400
    assert team.call("POST", "/api/posts", team.admin, {"text": "x" * 5001})[0] == 400


class FakeClaude:
    def __init__(self, text=None, stop="end_turn", fail=False):
        self.requests, self.fail = [], fail
        self.text = text if text is not None else json.dumps({"suggestions": [
            {"label": "Full showcase", "text": "❄️🩷 Frosted in pink! 🩷❄️\n#TheLookingGlass"},
            {"label": "Short", "text": "Pink perfection by our Sav! 😍"},
            {"label": "Question", "text": "Pink or red for Christmas? 👀"},
            {"label": "Extra", "text": "dropped"}]})
        self.stop = stop
        outer = self

        class Messages:
            def create(self, **kw):
                outer.requests.append(kw)
                if outer.fail:
                    raise RuntimeError("boom")
                block = type("B", (), {"type": "text", "text": outer.text})()
                return type("R", (), {"stop_reason": outer.stop, "content": [block]})()

        self.beta = type("Beta", (), {"messages": Messages()})()


def test_the_writer_runs_in_the_background_and_gives_three(team):
    media_id = _photo(team, team.admin)
    status, out = team.call("POST", "/api/posts/suggest", team.admin, {"brief": "nails, xmas style post please", "artist": "Sav", "media": [media_id]})
    assert status == 202 and team.jobs == [{"tlg_job": "suggest", "job_id": out["job"]}]
    assert team.call("GET", f"/api/posts/suggest/{out['job']}", team.admin)[1]["status"] == "working"
    claude = FakeClaude()
    handler.lambda_handler(team.jobs[0], store=team.store, bucket=team.bucket, writer_client=claude)
    status, done = team.call("GET", f"/api/posts/suggest/{out['job']}", team.admin)
    assert done["status"] == "done" and [s["label"] for s in done["suggestions"]] == ["Full showcase", "Short", "Question"]
    sent = claude.requests[0]
    content = sent["messages"][0]["content"]
    assert any(b["type"] == "image" and b["source"]["media_type"] == "image/jpeg" for b in content)
    assert "Brief: nails, xmas style post please" in content[-1]["text"] and "Princess Savina" in content[-1]["text"]
    assert "Frosted in pink" in sent["system"][0]["text"]  # the Page's own posts are the examples
    assert sent["output_config"]["format"]["type"] == "json_schema"
    # Only the person who asked can read the job.
    assert team.call("GET", f"/api/posts/suggest/{out['job']}", team.user)[0] == 404


def test_the_writer_says_why_when_it_fails(team):
    _, out = team.call("POST", "/api/posts/suggest", team.user, {"brief": "hair, blonde"})
    handler.lambda_handler(team.jobs[0], store=team.store, bucket=team.bucket, writer_client=FakeClaude(fail=True))
    done = team.call("GET", f"/api/posts/suggest/{out['job']}", team.user)[1]
    assert done["status"] == "failed" and "Try again" in done["error"]
    assert team.call("POST", "/api/posts/suggest", team.user, {"brief": " "})[0] == 400


def test_a_rework_sends_the_draft_and_the_change():
    blocks = writer.user_content("nails", "", [], draft="Old post", change="shorter")
    text = blocks[-1]["text"]
    assert "Earlier draft:\nOld post" in text and "Change wanted: shorter" in text and "credit 'our team'" in text
    assert not any(b["type"] == "image" for b in blocks)


def test_setup_writes_the_posting_token():
    held, changed = setup.merge({"vapid_private_key": "k", "vapid_public_key": "p"}, {"POSTS_PAGE_TOKEN": "T", "POSTS_PAGE_ID": "625"})
    assert held["posts_page_token"] == "T" and held["posts_page_id"] == "625" and changed == ["posts_page_token", "posts_page_id"]


# -- boosts (adverts) ------------------------------------------------------------------

BOOST = {"total": 20, "days": 5, "goal": "engagement", "age_min": 20, "age_max": 55, "gender": "women",
         "places": [{"type": "salon", "radius": 8}, {"type": "city", "key": "817200", "name": "Telford", "radius": 10}],
         "interests": [{"id": "6003", "name": "Nail art (cosmetics)"}]}


def test_a_boost_must_fit_the_rules():
    assert ads.plan(BOOST)["daily_pence"] == 400
    for spec, why in [({**BOOST, "total": 50.01}, "£50"), ({**BOOST, "total": 3, "days": 5}, "£1 a day"),
                      ({**BOOST, "days": 31}, "30 days"), ({**BOOST, "places": []}, "place"), ({**BOOST, "total": "x"}, "budget")]:
        with pytest.raises(ads.AdError, match=why):
            ads.plan(spec)
    b = ads.plan({**BOOST, "places": [{"type": "city", "key": "1", "name": "Ludlow", "radius": 4}], "age_min": 70, "gender": "?"})
    assert b["places"][0]["radius"] == 0 and b["age_min"] == 65 and b["age_max"] == 65 and b["gender"] == "all"


def test_the_audience_is_what_the_team_picked():
    t = ads.targeting(ads.plan(BOOST))
    assert t["geo_locations"]["custom_locations"] == [{"latitude": 52.709065, "longitude": -2.75532, "radius": 8, "distance_unit": "mile"}]
    assert t["geo_locations"]["cities"] == [{"key": "817200", "radius": 10, "distance_unit": "mile"}]
    assert t["genders"] == [2] and (t["age_min"], t["age_max"]) == (20, 55)
    assert t["flexible_spec"] == [{"interests": [{"id": "6003", "name": "Nail art (cosmetics)"}]}]
    assert t["publisher_platforms"] == ["facebook", "instagram"] and t["targeting_automation"] == {"advantage_audience": 0}
    assert ads.targeting(ads.plan({**BOOST, "instagram": False, "gender": "all"}))["publisher_platforms"] == ["facebook"]


def test_an_admin_posts_and_boosts_in_one_go(team):
    status, post = team.call("POST", "/api/posts", team.admin, {"text": "Xmas nails!", "boost": BOOST})
    assert status == 200 and post["status"] == "hidden"
    b = post["boosts"][0]
    assert b["status"] == "review" and b["ad_id"] == "ad1" and b["started_by"] == "Danny" and b["summary"] == "£20.00 over 5 days"
    adset = team.fb.ad_calls("/adsets")[0][2]
    assert adset["lifetime_budget"] == "2000" and adset["optimization_goal"] == "POST_ENGAGEMENT" and adset["destination_type"] == "ON_POST"
    assert json.loads(adset["targeting"])["genders"] == [2]
    creative = team.fb.ad_calls("/adcreatives")[0][2]
    assert creative["object_story_id"] == "page_post1" and creative["instagram_user_id"] == ads.instagram_id()
    camp = team.fb.ad_calls("/campaigns")[0][2]
    assert camp["special_ad_categories"] == "[]" and team.fb.ad_calls("/campaigns")[0][1].endswith("act_1258678249237825/campaigns")


def test_a_users_boost_starts_when_the_post_is_approved_and_comes_off_her_limit(team):
    _, post = team.post_as(team.user, {"text": "Mine", "boost": BOOST})
    assert post["boosts"][0]["status"] == "pending" and not team.fb.ad_calls("/campaigns")
    assert not team.store.member("lori").get("ad_used_pence")
    team.pushes.clear()
    status, post = team.call("POST", f"/api/posts/{post['id']}/approve", team.admin, {})
    b = post["boosts"][0]
    assert status == 200 and post["status"] == "hidden" and b["status"] == "review" and b["charged_pence"] == 2000
    assert team.store.member("lori")["ad_used_pence"] == 2000
    me = team.call("GET", "/api/me", team.user)[1]
    assert me["ad"] == {"limit": 6000, "used": 2000, "left": 4000}
    assert team.call("GET", "/api/me", team.admin)[1]["ad"] is None  # admins: no limit
    assert [e for e, _ in team.pushes] == ["https://push/lori"]  # told it was approved


def test_a_boost_over_the_limit_is_refused_and_admins_hear_when_it_runs_out(team):
    team.approved({"text": "One", "boost": {**BOOST, "total": 40, "days": 10}})
    status, err = team.post_as(team.user, {"text": "Two", "boost": {**BOOST, "total": 25}})
    assert status == 400 and "£20.00 left of £60" in err["error"] and len(team.store.posts()) == 1  # the second was not sent
    team.pushes.clear()
    _, post = team.approved({"text": "Three", "boost": {**BOOST, "total": 20}})
    assert post["boosts"][0]["status"] == "review" and team.store.member("lori")["ad_used_pence"] == 6000
    assert [e for e, _ in team.pushes if "advert limit" in _["title"]] == ["https://push/danny"]
    status, err = team.call("POST", f"/api/posts/{post['id']}/boost", team.user, {**BOOST, "total": 5})
    assert status == 400 and "used up" in err["error"]


def test_an_admin_resets_the_limit_once_she_has_paid(team):
    team.approved({"text": "One", "boost": BOOST})
    assert team.call("POST", "/api/team/lori/ad-reset", team.user)[0] == 403
    status, out = team.call("POST", "/api/team/lori/ad-reset", team.admin)
    assert status == 200 and out["ad"]["used"] == 0 and out["ad_resets"][-1]["paid_pence"] == 2000 and out["ad_resets"][-1]["by"] == "Danny"
    row = next(m for m in team.call("GET", "/api/team", team.admin)[1]["members"] if m["fb_id"] == "lori")
    assert row["ad"]["left"] == 6000 and row["ad_last_reset"]["paid_pence"] == 2000
    assert team.call("POST", "/api/team/danny/ad-reset", team.admin)[0] == 400


def test_an_admin_can_post_a_held_post_without_the_boost(team):
    _, post = team.post_as(team.user, {"text": "Mine", "boost": BOOST}, verdict="serious")
    assert post["boosts"][0]["status"] == "pending" and not team.fb.ad_calls("/campaigns")
    status, out = team.call("POST", f"/api/posts/{post['id']}/approve", team.admin, {"boost": False})
    assert status == 200 and out["boosts"][0]["status"] == "rejected" and not team.fb.ad_calls("/campaigns")
    assert not team.store.member("lori").get("ad_used_pence")


def test_approving_a_held_post_starts_its_boost_on_her_limit(team):
    _, post = team.post_as(team.user, {"text": "Mine", "boost": BOOST}, verdict="serious")
    status, out = team.call("POST", f"/api/posts/{post['id']}/approve", team.admin, {})
    assert status == 200 and out["boosts"][0]["status"] == "review" and team.store.member("lori")["ad_used_pence"] == 2000


def test_turning_a_post_down_turns_its_boost_down(team):
    _, post = team.post_as(team.user, {"text": "Mine", "boost": BOOST}, verdict="serious")
    _, out = team.call("POST", f"/api/posts/{post['id']}/reject", team.admin, {"note": "no"})
    assert out["boosts"][0]["status"] == "rejected"


def test_any_post_on_facebook_can_be_boosted_and_boosted_again(team):
    _, post = team.call("POST", "/api/posts", team.admin, {"text": "Danny's", "visible": True})
    _, waiting = team.post_as(team.user, {"text": "Not on yet"})
    assert team.call("POST", f"/api/posts/{waiting['id']}/boost", team.user, BOOST)[0] == 400  # not on Facebook yet
    _, mine = team.approved({"text": "Mine"})
    status, out = team.call("POST", f"/api/posts/{mine['id']}/boost", team.user, BOOST)
    assert status == 200 and out["boosts"][0]["status"] == "review"
    status, out = team.call("POST", f"/api/posts/{mine['id']}/boost", team.user, {**BOOST, "total": 10, "days": 2})
    assert status == 200 and out["boosts"][-1]["summary"] == "£10.00 over 2 days" and team.store.member("lori")["ad_used_pence"] == 3000
    status, out = team.call("POST", f"/api/posts/{post['id']}/boost", team.user, {**BOOST, "total": 10, "days": 2})
    assert status == 200 and out["boosts"][-1]["requested_by"] == "Lori-Dee"  # Danny's post, on her limit
    assert team.store.member("lori")["ad_used_pence"] == 4000
    status, out = team.call("POST", f"/api/posts/{post['id']}/boost", team.admin, {**BOOST, "total": 50, "days": 5})
    assert status == 200 and out["boosts"][-1]["status"] == "review"  # admins: no limit


def test_a_meta_refusal_tidies_up_and_can_be_tried_again(team):
    team.fb.ad_fail = "Your ad account has no payment method"
    status, post = team.call("POST", "/api/posts", team.admin, {"text": "x", "boost": BOOST})
    b = post["boosts"][0]
    assert status == 200 and post["status"] == "hidden" and b["status"] == "failed" and "payment" in b["error"]
    assert ("DELETE", "https://graph.facebook.com/v21.0/camp1") == team.fb.calls[-1][:2]
    team.fb.ad_fail = ""
    status, out = team.call("POST", f"/api/posts/{post['id']}/boosts/{b['id']}/retry", team.admin)
    assert status == 200 and out["boosts"][0]["status"] == "review" and "error" not in out["boosts"][0]


def test_a_refused_boost_costs_her_nothing_and_she_can_retry(team):
    team.fb.ad_fail = "Something Meta did not like"
    _, post = team.approved({"text": "x", "boost": BOOST})
    b = post["boosts"][0]
    assert b["status"] == "failed" and not team.store.member("lori").get("ad_used_pence")
    team.fb.ad_fail = ""
    status, out = team.call("POST", f"/api/posts/{post['id']}/boosts/{b['id']}/retry", team.user)
    assert status == 200 and out["boosts"][0]["status"] == "review" and team.store.member("lori")["ad_used_pence"] == 2000


def test_stopping_early_gives_back_what_was_not_spent(team):
    _, post = team.approved({"text": "x", "boost": BOOST})
    bid = post["boosts"][0]["id"]
    team.fb.ad_status = "CAMPAIGN_PAUSED"
    status, out = team.call("POST", f"/api/posts/{post['id']}/boosts/{bid}/stop", team.user)  # she can stop her own
    b = out["boosts"][0]
    assert status == 200 and b["status"] == "stopped" and b["given_back_pence"] == 2000 - 321 and b["charged_pence"] == 321
    assert team.store.member("lori")["ad_used_pence"] == 321


def test_an_admin_can_stop_an_advert(team):
    _, post = team.call("POST", "/api/posts", team.admin, {"text": "x", "boost": BOOST})
    bid = post["boosts"][0]["id"]
    team.fb.ad_status = "CAMPAIGN_PAUSED"
    status, out = team.call("POST", f"/api/posts/{post['id']}/boosts/{bid}/stop", team.admin)
    assert status == 200 and out["boosts"][0]["status"] == "stopped" and out["boosts"][0]["stopped_by"] == "Danny"
    assert team.fb.ad_calls("/camp1")[0][2]["status"] == "PAUSED"
    assert team.call("POST", f"/api/posts/{post['id']}/boosts/{bid}/stop", team.admin)[0] == 400


def test_opening_a_post_brings_the_results_in(team):
    _, post = team.call("POST", "/api/posts", team.admin, {"text": "x", "boost": BOOST})
    team.fb.ad_status = "ACTIVE"
    _, out = team.call("GET", f"/api/posts/{post['id']}", team.admin)
    b = out["boosts"][0]
    assert b["status"] == "running" and b["results"] == {"spend": 3.21, "reach": 1500, "impressions": 2100, "clicks": 12, "engagement": 40}
    before = len(team.fb.calls)
    team.call("GET", f"/api/posts/{post['id']}", team.admin)
    assert len(team.fb.calls) == before  # read again only after a few minutes
    stored = team.store.post(post["id"])
    stored["boosts"][0]["checked_at"] = "2000-01-01T00:00:00+00:00"
    stored["boosts"][0]["ends_at"] = "2000-01-02T00:00:00+00:00"
    team.store.put_post({k: v for k, v in stored.items() if k != "GSI1SK"})
    assert team.call("GET", f"/api/posts/{post['id']}", team.admin)[1]["boosts"][0]["status"] == "finished"  # past its end date


def test_place_and_interest_search_and_the_reach_estimate(team):
    status, out = team.call("GET", "/api/ads/search", team.user, query={"kind": "place", "q": "Telford"})
    assert status == 200 and out["results"] == [{"type": "city", "key": "817200", "name": "Telford", "where": "England"}]
    out = team.call("GET", "/api/ads/search", team.user, query={"kind": "interest", "q": "nails"})[1]
    assert out["results"][0]["name"] == "Nail art (cosmetics)"
    status, out = team.call("POST", "/api/ads/estimate", team.user, BOOST)
    assert status == 200 and (out["low"], out["high"], out["daily_pence"]) == (17500, 20600, 400)
    assert team.call("POST", "/api/ads/estimate", team.user, {**BOOST, "total": 99})[0] == 400


def test_admins_see_what_waits_for_them_with_a_count(team):
    _, held = team.post_as(team.user, {"text": "Share to win!"}, verdict="serious")
    team.call("POST", "/api/posts", team.admin, {"text": "Danny's, straight on"})
    assert team.call("GET", "/api/me", team.admin)[1]["approvals"] == 1
    assert team.call("GET", "/api/me", team.user)[1]["approvals"] == 0
    assert [p["id"] for p in team.call("GET", "/api/posts", team.admin, query={"waiting": "1"})[1]["posts"]] == [held["id"]]
    assert team.pushes[0][1]["title"] == "Approval needed: Lori-Dee's post" and team.pushes[0][1]["approvals"] == 1
    team.call("POST", f"/api/posts/{held['id']}/approve", team.admin, {})
    assert team.call("GET", "/api/me", team.admin)[1]["approvals"] == 0


def test_a_users_post_facebook_refuses_on_approval_stays_waiting(team):
    _, post = team.post_as(team.user, {"text": "Hello"})
    team.fb.fail = "(#200) Not allowed"
    status, out = team.call("POST", f"/api/posts/{post['id']}/approve", team.admin, {})
    assert status == 502 and out["post"]["status"] == "failed"
    assert team.call("GET", "/api/me", team.admin)[1]["approvals"] == 1
