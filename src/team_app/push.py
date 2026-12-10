"""Web push (RFC 8030) with VAPID (RFC 8292) and aes128gcm payload
encryption (RFC 8291, RFC 8188), on `cryptography` and `requests` only.

Written out here rather than taken from pywebpush: pywebpush, http-ece and
py-vapid ship as source only, and the Lambda bundle installs binary wheels
only (scripts/build_lambda.sh).

Keys live in the team app's secret (TEAM_SECRET_ARN) as `vapid_private_key`
(the raw 32-byte P-256 scalar, base64url) and `vapid_public_key` (the
uncompressed point, base64url: what the browser's applicationServerKey takes).
scripts/team_app_setup.py makes them once and never rotates them: a new pair
would orphan every phone's subscription.
"""
from __future__ import annotations

import base64
import json
import os
import time
from urllib.parse import urlsplit

TTL_SECONDS = 24 * 3600
RECORD_SIZE = 4096
TIMEOUT = 10


class Gone(Exception):
    """The subscription no longer exists (HTTP 404 or 410): delete it."""


class PushError(Exception):
    pass


def b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _private_key(raw_b64: str):
    from cryptography.hazmat.primitives.asymmetric import ec

    return ec.derive_private_key(int.from_bytes(b64url_decode(raw_b64), "big"), ec.SECP256R1())


def _public_bytes(key) -> bytes:
    from cryptography.hazmat.primitives import serialization

    return key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def _hkdf(salt: bytes, ikm: bytes, info: bytes, length: int) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(ikm)


def encrypt(payload: bytes, p256dh: str, auth: str, *, salt: bytes | None = None, server_key=None) -> bytes:
    """aes128gcm body for one subscription (RFC 8291 section 3.4), single record."""
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    ua_public = b64url_decode(p256dh)
    auth_secret = b64url_decode(auth)
    server_key = server_key or ec.generate_private_key(ec.SECP256R1())
    as_public = _public_bytes(server_key)
    ua_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public)
    shared = server_key.exchange(ec.ECDH(), ua_key)
    ikm = _hkdf(auth_secret, shared, b"WebPush: info\x00" + ua_public + as_public, 32)
    salt = salt or os.urandom(16)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    if len(payload) + 1 + 16 > RECORD_SIZE:
        raise PushError("payload too large for one record")
    ciphertext = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
    header = salt + RECORD_SIZE.to_bytes(4, "big") + bytes([len(as_public)]) + as_public
    return header + ciphertext


def vapid_header(endpoint: str, private_key: str, subject: str, *, now: float | None = None) -> str:
    """`Authorization: vapid t=<jwt>, k=<public key>` for the endpoint's push service."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

    parts = urlsplit(endpoint)
    claims = {"aud": f"{parts.scheme}://{parts.netloc}", "exp": int((now or time.time()) + 12 * 3600), "sub": subject}
    signing_input = b64url(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode()) + "." + \
        b64url(json.dumps(claims, separators=(",", ":")).encode())
    key = _private_key(private_key)
    r, s = decode_dss_signature(key.sign(signing_input.encode(), ec.ECDSA(hashes.SHA256())))
    token = signing_input + "." + b64url(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return f"vapid t={token}, k={b64url(_public_bytes(key))}"


def send(subscription: dict, payload: dict, *, private_key: str, subject: str, http=None) -> None:
    """Send one notification. Raises Gone for a dead subscription, PushError for anything else."""
    if http is None:
        import requests as http
    endpoint = subscription["endpoint"]
    keys = subscription.get("keys") or {}
    body = encrypt(json.dumps(payload).encode(), keys["p256dh"], keys["auth"])
    resp = http.post(endpoint, data=body, headers={
        "Authorization": vapid_header(endpoint, private_key, subject),
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        "TTL": str(TTL_SECONDS),
        "Urgency": "high",
    }, timeout=TIMEOUT)
    if resp.status_code in (404, 410):
        raise Gone(str(resp.status_code))
    if resp.status_code >= 300:
        raise PushError(f"push service returned HTTP {resp.status_code}: {resp.text[:200]}")


def subject() -> str:
    """VAPID contact: the app's own address, so no personal email goes to the push services."""
    return os.environ.get("VAPID_SUBJECT") or "https://www.tlg-beauty.co.uk"
