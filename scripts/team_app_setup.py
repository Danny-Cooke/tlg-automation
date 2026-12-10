"""Fill the team app's secret (plan job 22). Run by the Team app workflow
after terraform apply; safe to run again.

    --secret-arn            terraform output team_secret_arn
    META_APP_ID             GitHub variable TLG_TEAM_META_APP_ID: the Meta app the team sign in through
    META_APP_SECRET         GitHub secret TLG_TEAM_META_APP_SECRET: that app's secret
    META_LOGIN_CONFIG_ID    GitHub variable TLG_TEAM_META_LOGIN_CONFIG_ID (optional): a "Facebook Login
                            for Business" configuration id; empty uses the plain Facebook Login dialog
    POSTS_PAGE_TOKEN        GitHub secret TLG_POSTS_META_TOKEN: the "TLG Posts" system user's token
                            (Meta app "TLG Posts"), used only to post to the Page (stage 2)
    POSTS_PAGE_ID           the Facebook Page posts go to (the workflow passes The Looking Glass's)

The web-push (VAPID) key pair is made the first time and then kept for good:
a new pair would cut off every phone that has switched notifications on.
Meta values are written when given and left alone when not. Nothing secret
is printed.
"""
from __future__ import annotations

import argparse
import base64
import json
import os


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def vapid_pair() -> tuple[str, str]:
    """(private, public): the raw 32-byte scalar and the 65-byte uncompressed point, base64url."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    private = key.private_numbers().private_value.to_bytes(32, "big")
    public = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return b64url(private), b64url(public)


def merge(held: dict, env: dict) -> tuple[dict, list[str]]:
    """What the secret should hold now, and what changed (names only)."""
    out, changed = dict(held), []
    if not out.get("vapid_private_key") or not out.get("vapid_public_key"):
        out["vapid_private_key"], out["vapid_public_key"] = vapid_pair()
        changed.append("web-push keys created")
    for env_name, key in (("META_APP_ID", "meta_app_id"), ("META_APP_SECRET", "meta_app_secret"),
                          ("META_LOGIN_CONFIG_ID", "meta_login_config_id"),
                          ("POSTS_PAGE_TOKEN", "posts_page_token"), ("POSTS_PAGE_ID", "posts_page_id")):
        value = (env.get(env_name) or "").strip()
        if value and out.get(key) != value:
            out[key] = value
            changed.append(key)
    return out, changed


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--secret-arn", required=True)
    args = ap.parse_args()
    import boto3

    sm = boto3.client("secretsmanager")
    try:
        held = json.loads(sm.get_secret_value(SecretId=args.secret_arn)["SecretString"] or "{}")
    except sm.exceptions.ResourceNotFoundException:
        held = {}
    new, changed = merge(held, dict(os.environ))
    if changed:
        sm.put_secret_value(SecretId=args.secret_arn, SecretString=json.dumps(new))
        print("Team app secret updated:", ", ".join(changed))
    else:
        print("Team app secret unchanged.")
    if not new.get("meta_app_id") or not new.get("meta_app_secret"):
        print("Facebook sign-in is not set up yet: set TLG_TEAM_META_APP_ID and the TLG_TEAM_META_APP_SECRET secret.")
    if not new.get("posts_page_token"):
        print("Posting is not set up yet: set the TLG_POSTS_META_TOKEN secret.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
