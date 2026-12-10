"""Facebook Login, server side (authorization-code flow).

The browser goes to Facebook's dialog by a full-page redirect, not the JS SDK's
popup: popups do not come back into an iPhone home-screen app. Facebook sends
the browser back to /api/auth/callback with a code; the Lambda swaps it for a
user token with the app secret, reads the person's app-scoped id and name, and
throws the token away. Phase 1 needs nothing else from Meta.

Only people with a role on the Meta app (admin, developer, tester) can get past
the dialog while the app is in Development mode, which is how it stays without
App Review (plan job 22).
"""
from __future__ import annotations

import hashlib
import hmac
import os
from urllib.parse import urlencode

GRAPH_VERSION = os.environ.get("GRAPH_API_VERSION", "v21.0")
DIALOG = f"https://www.facebook.com/{GRAPH_VERSION}/dialog/oauth"
GRAPH = f"https://graph.facebook.com/{GRAPH_VERSION}"
TIMEOUT = 10


class LoginError(Exception):
    pass


def callback_url(site: str) -> str:
    return f"{site}/api/auth/callback"


def dialog_url(*, app_id: str, site: str, state: str, config_id: str = "") -> str:
    params = {"client_id": app_id, "redirect_uri": callback_url(site), "state": state, "response_type": "code"}
    if config_id:
        params["config_id"] = config_id  # Facebook Login for Business
    else:
        params["scope"] = "public_profile"
    return f"{DIALOG}?{urlencode(params)}"


def _proof(token: str, app_secret: str) -> str:
    return hmac.new(app_secret.encode(), token.encode(), hashlib.sha256).hexdigest()


def identify(code: str, *, app_id: str, app_secret: str, site: str, http=None) -> dict:
    """Code to {"id", "name"} of the person who signed in."""
    if http is None:
        import requests as http
    resp = http.get(f"{GRAPH}/oauth/access_token", params={
        "client_id": app_id, "client_secret": app_secret, "redirect_uri": callback_url(site), "code": code,
    }, timeout=TIMEOUT)
    body = resp.json() if resp.content else {}
    token = body.get("access_token")
    if resp.status_code != 200 or not token:
        raise LoginError(((body.get("error") or {}).get("message") or f"HTTP {resp.status_code}")[:200])
    resp = http.get(f"{GRAPH}/me", params={
        "fields": "id,name", "access_token": token, "appsecret_proof": _proof(token, app_secret),
    }, timeout=TIMEOUT)
    me = resp.json() if resp.content else {}
    if resp.status_code != 200 or not me.get("id"):
        raise LoginError(((me.get("error") or {}).get("message") or f"HTTP {resp.status_code}")[:200])
    return {"id": str(me["id"]), "name": me.get("name") or ""}
