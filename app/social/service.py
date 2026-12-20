"""
The scheduler's logic: sealing tokens, the sign-in round trip, checking and planning posts, and publishing
whatever is due (called by Cloud Scheduler every 15 minutes).

Publishing is safe to repeat: each post keeps a result per account, and an account already marked done is never
posted to again, so a run that dies half-way, or two runs at once, cannot post twice.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .providers import Media, ProviderError, StillProcessing, check_post
from .storage import MAX_BYTES, TYPES

UTC = timezone.utc
MAX_ATTEMPTS = 3            # network trouble / rate limits: tried again on the next runs
MAX_PROCESSING_CHECKS = 24  # Instagram video still processing: checked on each run, up to ~6 hours
STATE_TTL = 15 * 60
FLOWS = {"linkedin": ("linkedin",), "meta": ("facebook", "instagram")}


class SocialError(Exception):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.message = message
        self.status = status


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class SocialService:
    def __init__(self, store, storage, networks, vault, secret: bytes, tz: str = "Asia/Kolkata", clock=None):
        self.store = store
        self.storage = storage
        self.networks = networks
        self.vault = vault
        self._key = hmac.new(secret, b"social-oauth-state", hashlib.sha256).digest()
        self.tz = ZoneInfo(tz)
        self.tz_name = tz
        self._now = clock or (lambda: datetime.now(UTC))

    def now(self) -> datetime:
        return self._now()

    # --- tokens (AES-256-GCM, bound to the account) ----------------------------------------------------------------
    @staticmethod
    def _aad(provider: str, external_id: str) -> str:
        return f"social:{provider}:{external_id}"

    def token(self, account: dict) -> str:
        if self.vault is None:
            raise SocialError("Tokens can't be read until BYOK_ENCRYPTION_KEY is set on the server.", 503)
        return self.vault.open(self._aad(account["provider"], account["external_id"]),
                               account["ciphertext"], account["nonce"], account["key_version"])

    # --- sign-in round trip ---------------------------------------------------------------------------------------
    def state_for(self, flow: str, admin_id: str) -> str:
        body = _b64(json.dumps({"f": flow, "a": str(admin_id), "e": int(time.time()) + STATE_TTL,
                                "n": uuid.uuid4().hex}).encode())
        return body + "." + _b64(hmac.new(self._key, body.encode(), hashlib.sha256).digest())

    def read_state(self, state: str, flow: str) -> str:
        try:
            body, sig = state.split(".", 1)
            good = hmac.compare_digest(_unb64(sig), hmac.new(self._key, body.encode(), hashlib.sha256).digest())
            d = json.loads(_unb64(body))
        except (ValueError, TypeError):
            raise SocialError("The sign-in link is not valid. Start again from the admin page.", 400)
        if not good or d.get("f") != flow:
            raise SocialError("The sign-in link is not valid. Start again from the admin page.", 400)
        if d.get("e", 0) < time.time():
            raise SocialError("The sign-in took too long. Start again from the admin page.", 400)
        return d["a"]

    def connect(self, flow: str, code: str, redirect_uri: str, admin_id: str) -> list[dict]:
        if self.vault is None:
            raise SocialError("Tokens can't be stored until BYOK_ENCRYPTION_KEY is set on the server.", 503)
        try:
            found = self.networks.client(flow).connect(code, redirect_uri)
        except ProviderError as e:
            raise SocialError(e.message, 502)
        out = []
        for a in found:
            sealed = self.vault.seal(self._aad(a.provider, a.external_id), a.token)
            self.store.save_account(a.provider, a.external_id, a.name, sealed, a.expires_at, admin_id)
            out.append({"provider": a.provider, "name": a.name})
        return out

    # --- views --------------------------------------------------------------------------------------------------
    def account_view(self, a: dict) -> dict:
        exp = a.get("expires_at")
        days = None if exp is None else (exp - self.now()).days
        return {"id": a["id"], "provider": a["provider"], "name": a["name"],
                "connected_at": a["connected_at"].isoformat(), "expires_at": exp.isoformat() if exp else None,
                "days_left": days, "expired": days is not None and exp <= self.now(),
                "expiring_soon": days is not None and days < 10}

    def media_view(self, m: dict) -> dict:
        return {"id": m["id"], "kind": m["kind"], "filename": m["filename"], "content_type": m["content_type"],
                "url": self.storage.view_url(m["storage_key"])}

    def post_view(self, p: dict, media: dict[str, dict] | None = None) -> dict:
        media = media if media is not None else {m["id"]: m for m in self.store.media(p["media_ids"])}
        return {"id": p["id"], "text": p["text"], "run_at": p["run_at"].isoformat(),
                "local": p["run_at"].astimezone(self.tz).strftime("%Y-%m-%d %H:%M"), "status": p["status"],
                "account_ids": p["account_ids"], "source": p["source"],
                "media": [self.media_view(media[m]) for m in p["media_ids"] if m in media],
                "results": {k: {x: v.get(x) for x in ("status", "url", "error", "at")} for k, v in p["results"].items()}}

    # --- media --------------------------------------------------------------------------------------------------
    def new_upload(self, content_type: str, filename: str, admin_id: str) -> dict:
        kind = TYPES.get(content_type)
        if kind is None:
            raise SocialError("Use a JPEG or PNG image, or an MP4 or MOV video.")
        ext = {"image/jpeg": "jpg", "image/png": "png", "video/mp4": "mp4", "video/quicktime": "mov"}[content_type]
        key = f"social/{self.now():%Y/%m}/{uuid.uuid4().hex}.{ext}"
        row = self.store.add_media(key, content_type, kind, filename[:200], admin_id)
        return {"media": {"id": row["id"], "kind": kind, "filename": row["filename"]},
                "upload_url": self.storage.upload_url(key, content_type), "content_type": content_type,
                "max_bytes": MAX_BYTES[kind]}

    def check_upload(self, media_id: str) -> dict:
        rows = self.store.media([media_id])
        if not rows:
            raise SocialError("That file was not found.", 404)
        m = rows[0]
        size = self.storage.size(m["storage_key"])
        if size is None:
            raise SocialError("The upload did not arrive. Try again.", 409)
        if size > MAX_BYTES[m["kind"]]:
            self.storage.delete(m["storage_key"])
            raise SocialError(f"That {m['kind']} is too large (max {MAX_BYTES[m['kind']] // (1024 * 1024)} MB).")
        return self.media_view(m)

    # --- checking and planning posts -------------------------------------------------------------------------------
    def local_time(self, day: str, hm: str) -> datetime:
        try:
            d = date.fromisoformat(day)
            h, m = (int(x) for x in hm.split(":"))
            return datetime(d.year, d.month, d.day, h, m, tzinfo=self.tz).astimezone(UTC)
        except (ValueError, TypeError):
            raise SocialError(f"'{day} {hm}' is not a date (YYYY-MM-DD) and time (HH:MM).")

    def validate(self, text: str, account_ids: list[str], media_ids: list[str]) -> list[str]:
        """Problems with this post, one per account that can't take it; empty when it's fine."""
        accounts = {a["id"]: a for a in self.store.accounts()}
        if not account_ids:
            return ["Pick at least one account."]
        media = self.store.media(media_ids)
        if len(media) != len(media_ids):
            return ["A picked file is missing. Upload it again."]
        out = []
        for aid in dict.fromkeys(account_ids):
            a = accounts.get(aid)
            if a is None:
                out.append("A picked account is no longer connected.")
                continue
            why = check_post(a["provider"], text, media)
            if why:
                out.append(f"{a['name']}: {why}")
        return out

    def plan(self, count: int, start_day: str, times: list[str], skip_days: list[int] | None = None,
             after: datetime | None = None) -> list[datetime]:
        """`count` posting times: each day from start_day at the given local times, skipping weekdays in skip_days
        (0 = Monday) and anything not after `after` (default: now)."""
        if not times:
            raise SocialError("Add at least one posting time.")
        slots = sorted({t.strip() for t in times if t.strip()})
        skip = set(skip_days or [])
        if len(skip) >= 7:
            raise SocialError("Leave at least one day of the week to post on.")
        after = after or self.now()
        out: list[datetime] = []
        day = date.fromisoformat(start_day) if start_day else self.now().astimezone(self.tz).date()
        guard = 0
        while len(out) < count:
            if day.weekday() not in skip:
                for t in slots:
                    at = self.local_time(day.isoformat(), t)
                    if at > after and len(out) < count:
                        out.append(at)
            day += timedelta(days=1)
            guard += 1
            if guard > 5000:
                raise SocialError("Those settings don't leave enough posting times.")
        return out

    # --- publishing ------------------------------------------------------------------------------------------------
    def _media(self, rows: list[dict]) -> list[Media]:
        out = []
        for m in rows:
            cache: dict = {}

            def read(key=m["storage_key"], cache=cache):
                if "b" not in cache:
                    cache["b"] = self.storage.read(key)
                return cache["b"]
            out.append(Media(m["kind"], m["content_type"], self.storage.view_url(m["storage_key"]), read))
        return out

    def publish_post(self, p: dict) -> dict:
        accounts = {a["id"]: a for a in self.store.accounts()}
        media = self._media(self.store.media(p["media_ids"]))
        results = dict(p["results"])
        stamp = self.now().isoformat()
        for aid in p["account_ids"]:
            r = dict(results.get(aid) or {})
            if r.get("status") in ("done", "failed"):
                continue
            a = accounts.get(aid)
            if a is None:
                results[aid] = {**r, "status": "failed", "error": "This account was disconnected.", "at": stamp}
                continue
            if a.get("expires_at") and a["expires_at"] <= self.now():
                results[aid] = {**r, "status": "failed", "at": stamp, "error": "The account's sign-in expired. "
                                "Reconnect it on the Social page, then use Retry."}
                continue
            try:
                out = self.networks.publish(a, self.token(a), p["text"], media, r)
                results[aid] = {"status": "done", "external_id": out.external_id, "url": out.url, "at": stamp}
            except StillProcessing as e:
                checks = r.get("checks", 0) + 1
                results[aid] = ({**r, "status": "failed", "error": "Instagram took too long to process the video.",
                                 "at": stamp} if checks > MAX_PROCESSING_CHECKS else
                                {**r, "status": "processing", "container": e.container, "checks": checks, "at": stamp})
            except ProviderError as e:
                attempts = r.get("attempts", 0) + 1
                error = ("The account's sign-in is no longer valid. Reconnect it on the Social page, then use Retry."
                         if e.reconnect else e.message)
                again = e.retry and attempts < MAX_ATTEMPTS
                results[aid] = {**r, "status": "retry" if again else "failed", "error": error, "attempts": attempts,
                                "at": stamp}
            except Exception:      # noqa: BLE001 - one bad post must not stop the rest of the run
                attempts = r.get("attempts", 0) + 1
                results[aid] = {**r, "status": "retry" if attempts < MAX_ATTEMPTS else "failed",
                                "error": "Unexpected error while publishing.", "attempts": attempts, "at": stamp}
        states = [results.get(a, {}).get("status") for a in p["account_ids"]]
        if any(s in ("retry", "processing") for s in states):
            status = "scheduled"
        elif states and all(s == "done" for s in states):
            status = "done"
        elif any(s == "done" for s in states):
            status = "partial"
        else:
            status = "failed"
        self.store.update_post(p["id"], status=status, results=results)
        return {"id": p["id"], "status": status}

    def publish_due(self, limit: int = 20) -> dict:
        done = [self.publish_post(p) for p in self.store.claim_due(self.now(), limit)]
        counts: dict[str, int] = {}
        for d in done:
            counts[d["status"]] = counts.get(d["status"], 0) + 1
        return {"posts": len(done), "by_status": counts}

    def retry(self, pid: str) -> None:
        """Failed accounts on a post are tried again on the next run; done ones are left alone."""
        p = self.store.post(pid)
        if p is None:
            raise SocialError("Post not found.", 404)
        if p["status"] not in ("failed", "partial"):
            raise SocialError("Only failed posts can be retried.", 409)
        results = {k: v for k, v in p["results"].items() if v.get("status") == "done"}
        self.store.update_post(pid, status="scheduled", results=results,
                               run_at=min(p["run_at"], self.now()))


def secret_from_env(cfg) -> bytes:
    return (os.environ.get("SOCIAL_STATE_SECRET") or cfg.byok_encryption_key or cfg.cron_token or "dev-only").encode()
