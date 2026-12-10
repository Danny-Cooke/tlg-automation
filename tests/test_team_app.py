"""Team app (plan job 22): categories, the SNS subscriber, web push, sign-in and the API."""
import importlib.util
import json
from pathlib import Path

import pytest

from bot import brain, escalation
from bot.state import Conversation
from team_app import auth, categories, handler, ingest, push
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
