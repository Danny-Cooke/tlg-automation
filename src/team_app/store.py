"""DynamoDB access for the team app. One table, PK/SK, GSI1 for lists.

    PK                  SK                  what
    MEMBER#<fb id>      PROFILE             name, role (admin|user), status (active|pending|removed),
                                            categories; GSI1PK=MEMBER, GSI1SK=<name>
    MEMBER#<fb id>      PUSH#<hash>         one device's web-push subscription
    SESSION#<hash>      SESSION             fb id, expires; `ttl` deletes it
    ESC#<id>            ESC                 one escalation; GSI1PK=ESC, GSI1SK=<received>#<id>; `ttl`
    META                BOOTSTRAP           exists once the first person has signed in
    POST#<id>           POST                one Facebook post (stage 2); GSI1PK=POST, GSI1SK=<created>#<id>
    MEDIA#<id>          MEDIA               one uploaded photo: owner, S3 key (bytes live in the media bucket)
    JOB#<id>            JOB                 one AI-writer run (posts.run_suggest); `ttl` deletes it after a day

Session tokens are stored as their SHA-256, never as sent.
"""
from __future__ import annotations

import hashlib
import os
import secrets
import time
from datetime import datetime, timezone

SESSION_DAYS = 90
ESCALATION_DAYS = 180


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, table=None):
        if table is None:
            import boto3

            table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
        self.table = table

    # -- members ----------------------------------------------------------

    def member(self, fb_id: str) -> dict | None:
        item = self.table.get_item(Key={"PK": f"MEMBER#{fb_id}", "SK": "PROFILE"}).get("Item")
        return item

    def members(self) -> list[dict]:
        items, kwargs = [], {}
        while True:
            from boto3.dynamodb.conditions import Key

            page = self.table.query(IndexName="GSI1", KeyConditionExpression=Key("GSI1PK").eq("MEMBER"), **kwargs)
            items += page.get("Items", [])
            if "LastEvaluatedKey" not in page:
                return items
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def put_member(self, member: dict) -> dict:
        item = {**member, "PK": f"MEMBER#{member['fb_id']}", "SK": "PROFILE", "GSI1PK": "MEMBER",
                "GSI1SK": (member.get("name") or member["fb_id"]).lower()}
        self.table.put_item(Item=item)
        return item

    def claim_bootstrap(self, fb_id: str) -> bool:
        """True for the one person who signs in first: they become the first admin."""
        try:
            self.table.put_item(
                Item={"PK": "META", "SK": "BOOTSTRAP", "fb_id": fb_id, "at": now_iso()},
                ConditionExpression="attribute_not_exists(PK)",
            )
            return True
        except Exception as exc:  # noqa: BLE001 - ConditionalCheckFailed means someone was first
            if "ConditionalCheckFailed" in type(exc).__name__ or "ConditionalCheckFailed" in str(exc):
                return False
            raise

    # -- sessions ---------------------------------------------------------

    def create_session(self, fb_id: str) -> str:
        token = secrets.token_urlsafe(32)
        expires = int(time.time()) + SESSION_DAYS * 86400
        self.table.put_item(Item={"PK": f"SESSION#{_hash(token)}", "SK": "SESSION", "fb_id": fb_id,
                                  "created_at": now_iso(), "ttl": expires})
        return token

    def session(self, token: str) -> str | None:
        if not token:
            return None
        item = self.table.get_item(Key={"PK": f"SESSION#{_hash(token)}", "SK": "SESSION"}).get("Item")
        if not item or int(item.get("ttl", 0)) < time.time():
            return None
        return item["fb_id"]

    def end_session(self, token: str) -> None:
        if token:
            self.table.delete_item(Key={"PK": f"SESSION#{_hash(token)}", "SK": "SESSION"})

    # -- sign-in codes ----------------------------------------------------------

    def remember_code(self, code: str, fb_id: str, seconds: int) -> None:
        """A Facebook code that has just been swapped, and who it was for (see handler.callback)."""
        self.table.put_item(Item={"PK": f"CODE#{_hash(code)}", "SK": "CODE", "fb_id": fb_id,
                                  "ttl": int(time.time()) + seconds})

    def take_code(self, code: str) -> str | None:
        """Who a recently swapped code was for, once: the record is deleted as it is read."""
        if not code:
            return None
        try:
            out = self.table.delete_item(Key={"PK": f"CODE#{_hash(code)}", "SK": "CODE"},
                                         ConditionExpression="attribute_exists(PK)", ReturnValues="ALL_OLD")
        except Exception as exc:  # noqa: BLE001 - ConditionalCheckFailed: no such code
            if "ConditionalCheckFailed" in type(exc).__name__ or "ConditionalCheckFailed" in str(exc):
                return None
            raise
        item = out.get("Attributes") or {}
        if not item or int(item.get("ttl", 0)) < time.time():
            return None
        return item.get("fb_id")

    # -- push subscriptions -------------------------------------------------

    def save_subscription(self, fb_id: str, subscription: dict, device: str = "") -> None:
        key = _hash(subscription["endpoint"])[:32]
        self.table.put_item(Item={"PK": f"MEMBER#{fb_id}", "SK": f"PUSH#{key}", "subscription": subscription,
                                  "device": device[:200], "created_at": now_iso()})

    def delete_subscription(self, fb_id: str, endpoint: str) -> None:
        self.table.delete_item(Key={"PK": f"MEMBER#{fb_id}", "SK": f"PUSH#{_hash(endpoint)[:32]}"})

    def subscriptions(self, fb_id: str) -> list[dict]:
        from boto3.dynamodb.conditions import Key

        page = self.table.query(KeyConditionExpression=Key("PK").eq(f"MEMBER#{fb_id}") & Key("SK").begins_with("PUSH#"))
        return [i["subscription"] for i in page.get("Items", [])]

    # -- escalations --------------------------------------------------------

    def put_escalation(self, esc: dict) -> None:
        item = {**esc, "PK": f"ESC#{esc['id']}", "SK": "ESC", "GSI1PK": "ESC",
                "GSI1SK": f"{esc['received_at']}#{esc['id']}", "ttl": int(time.time()) + ESCALATION_DAYS * 86400}
        self.table.put_item(Item=item)

    def escalation(self, esc_id: str) -> dict | None:
        return self.table.get_item(Key={"PK": f"ESC#{esc_id}", "SK": "ESC"}).get("Item")

    def escalations(self, limit: int = 50, before: str = "") -> list[dict]:
        from boto3.dynamodb.conditions import Key

        cond = Key("GSI1PK").eq("ESC")
        if before:
            cond = cond & Key("GSI1SK").lt(before)
        page = self.table.query(IndexName="GSI1", KeyConditionExpression=cond, ScanIndexForward=False, Limit=limit)
        return page.get("Items", [])

    # -- posts (stage 2) ----------------------------------------------------

    def put_post(self, post: dict) -> dict:
        item = {**post, "PK": f"POST#{post['id']}", "SK": "POST", "GSI1PK": "POST",
                "GSI1SK": f"{post['created_at']}#{post['id']}"}
        self.table.put_item(Item=item)
        return item

    def post(self, post_id: str) -> dict | None:
        return self.table.get_item(Key={"PK": f"POST#{post_id}", "SK": "POST"}).get("Item")

    def posts(self, limit: int = 50, before: str = "") -> list[dict]:
        from boto3.dynamodb.conditions import Key

        cond = Key("GSI1PK").eq("POST")
        if before:
            cond = cond & Key("GSI1SK").lt(before)
        page = self.table.query(IndexName="GSI1", KeyConditionExpression=cond, ScanIndexForward=False, Limit=limit)
        return page.get("Items", [])

    def put_media(self, media: dict) -> None:
        self.table.put_item(Item={**media, "PK": f"MEDIA#{media['id']}", "SK": "MEDIA"})

    def media(self, media_id: str) -> dict | None:
        return self.table.get_item(Key={"PK": f"MEDIA#{media_id}", "SK": "MEDIA"}).get("Item")

    def put_job(self, job: dict) -> None:
        self.table.put_item(Item={**job, "PK": f"JOB#{job['id']}", "SK": "JOB", "ttl": int(time.time()) + 86400})

    def job(self, job_id: str) -> dict | None:
        return self.table.get_item(Key={"PK": f"JOB#{job_id}", "SK": "JOB"}).get("Item")
