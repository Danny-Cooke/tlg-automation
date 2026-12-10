"""Photos for posts: the app resizes them on the phone, sends each one as
base64 JSON to /api/media, and they are kept in the media bucket under
media/<id>.jpg. CloudFront serves that bucket at /media/*, so the app can
show them and Instagram (later) can fetch them by URL.
"""
from __future__ import annotations

import base64
import binascii
import os

MAX_BYTES = 5 * 1024 * 1024
JPEG, PNG = b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n"


class BadImage(ValueError):
    pass


def decode(data_b64: str) -> tuple[bytes, str]:
    """Bytes and content type of an uploaded photo; JPEG or PNG only."""
    if "," in data_b64[:100]:  # a data: URL
        data_b64 = data_b64.split(",", 1)[1]
    try:
        raw = base64.b64decode(data_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise BadImage("That photo could not be read") from exc
    if len(raw) > MAX_BYTES:
        raise BadImage("That photo is too big (5 MB at most)")
    if raw.startswith(JPEG):
        return raw, "image/jpeg"
    if raw.startswith(PNG):
        return raw, "image/png"
    raise BadImage("Photos must be JPEG or PNG")


def key(media_id: str) -> str:
    return f"media/{media_id}.jpg"


class Bucket:
    def __init__(self, s3=None, bucket: str | None = None):
        if s3 is None:
            import boto3

            s3 = boto3.client("s3")
        self.s3, self.bucket = s3, bucket or os.environ.get("MEDIA_BUCKET", "")

    def put(self, media_id: str, data: bytes, content_type: str) -> None:
        self.s3.put_object(Bucket=self.bucket, Key=key(media_id), Body=data, ContentType=content_type,
                           CacheControl="public, max-age=31536000, immutable")

    def get(self, media_id: str) -> bytes:
        return self.s3.get_object(Bucket=self.bucket, Key=key(media_id))["Body"].read()
