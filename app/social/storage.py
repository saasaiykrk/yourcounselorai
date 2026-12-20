"""
Images and videos for scheduled posts, in a private bucket (SOCIAL_BUCKET). The browser uploads straight to the
bucket with a short-lived signed link, so large videos never pass through the API. Meta fetches media from a
short-lived signed link at publish time; LinkedIn gets the bytes from the server. Keys are made by the server.

GcsStorage signs links with the service's own identity (IAM signBlob), like video/reel/storage.py: no key file.
The bucket needs a CORS rule for PUT from the admin page (docs/SOCIAL-SCHEDULER.md).
"""
from __future__ import annotations

from datetime import timedelta

UPLOAD_TTL = timedelta(minutes=30)
VIEW_TTL = timedelta(hours=2)          # long enough for Meta to fetch a large video
MAX_BYTES = {"image": 8 * 1024 * 1024, "video": 500 * 1024 * 1024}
TYPES = {"image/jpeg": "image", "image/png": "image", "video/mp4": "video", "video/quicktime": "video"}


def _safe(key: str) -> str:
    parts = key.split("/")
    if not key or key.startswith("/") or any(p in ("", ".", "..") for p in parts):
        raise ValueError("bad storage key")
    return key


class MemoryStorage:
    """Dev mode and tests."""

    def __init__(self):
        self.files: dict[str, bytes] = {}

    def upload_url(self, key: str, content_type: str) -> str:
        return "memory://upload/" + _safe(key)

    def view_url(self, key: str) -> str:
        return "memory://view/" + _safe(key)

    def read(self, key: str) -> bytes:
        return self.files[_safe(key)]

    def size(self, key: str) -> int | None:
        f = self.files.get(_safe(key))
        return None if f is None else len(f)

    def delete(self, key: str) -> None:
        self.files.pop(_safe(key), None)


class GcsStorage:
    def __init__(self, bucket: str):
        from google.cloud import storage  # imported only when the scheduler is switched on
        import google.auth
        from google.auth.transport.requests import Request
        self._creds, _ = google.auth.default()
        self._request = Request
        self._bucket = storage.Client().bucket(bucket)

    def _sign_args(self) -> dict:
        self._creds.refresh(self._request())
        return {"service_account_email": self._creds.service_account_email, "access_token": self._creds.token}

    def upload_url(self, key: str, content_type: str) -> str:
        return self._bucket.blob(_safe(key)).generate_signed_url(
            version="v4", expiration=UPLOAD_TTL, method="PUT", content_type=content_type, **self._sign_args())

    def view_url(self, key: str) -> str:
        return self._bucket.blob(_safe(key)).generate_signed_url(
            version="v4", expiration=VIEW_TTL, method="GET", **self._sign_args())

    def read(self, key: str) -> bytes:
        return self._bucket.blob(_safe(key)).download_as_bytes()

    def size(self, key: str) -> int | None:
        b = self._bucket.get_blob(_safe(key))
        return None if b is None else b.size

    def delete(self, key: str) -> None:
        try:
            self._bucket.blob(_safe(key)).delete()
        except Exception:      # noqa: BLE001 - already gone
            pass
