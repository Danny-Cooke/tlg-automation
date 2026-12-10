"""The team app's secret and site address, read once per container.

TEAM_SECRET_ARN holds JSON written by scripts/team_app_setup.py:
    meta_app_id, meta_app_secret   the Meta app the team sign in through
    meta_login_config_id           optional: a "Facebook Login for Business" configuration id;
                                   when empty the plain Facebook Login dialog is used
    vapid_private_key, vapid_public_key
    posts_page_token, posts_page_id   stage 2: the "TLG Posts" system user's token and the Page
SITE_URL_PARAM names the SSM parameter holding the site's https origin
(Terraform writes it; the Lambda cannot be told directly without a cycle
through CloudFront).
"""
from __future__ import annotations

import json
import os
from functools import lru_cache


@lru_cache(maxsize=1)
def secret() -> dict:
    arn = os.environ.get("TEAM_SECRET_ARN")
    if not arn:
        return {}
    import boto3

    raw = boto3.client("secretsmanager").get_secret_value(SecretId=arn).get("SecretString") or "{}"
    return json.loads(raw)


@lru_cache(maxsize=1)
def site_url() -> str:
    if os.environ.get("SITE_URL"):
        return os.environ["SITE_URL"].rstrip("/")
    name = os.environ.get("SITE_URL_PARAM")
    if not name:
        return ""
    import boto3

    return boto3.client("ssm").get_parameter(Name=name)["Parameter"]["Value"].rstrip("/")
