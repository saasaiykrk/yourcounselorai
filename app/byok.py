"""
"Use my own AI key" (BYOK Scale): storing, checking and using a clinician's own Google Gemini API key
(owner, 26 Dec 2026: Gemini keys only). With it the counsellor's AI-Guided reports and all their Growth Studio AI
work (scripts, guides, the reel editor) run on their own key, never ours.

  * The key is encrypted with AES-256-GCM before it is stored. The encryption key comes from
    Secret Manager (BYOK_ENCRYPTION_KEY, 32 bytes, base64) and is versioned so it can be rotated;
    the clinician's id is bound in as associated data, so a stored key cannot be moved to
    another account.
  * No endpoint ever returns the key: only its last 4 characters and whether it works.
  * The key is checked with a cheap call (reading the model's details: no tokens used) before it is
    saved. It writes with the approved Gemini model only (app/ai_models.py, CLAUDE.md rule 3).
  * If the clinician's key fails, the error says why; the platform key is never used instead.
"""
from __future__ import annotations

import base64
import os
from dataclasses import dataclass

GEMINI_PREFIX = "AIza"          # Google AI Studio (Gemini API) keys
ANTHROPIC_PREFIX = "sk-ant-"    # recognised only to say clearly that it is not taken


class ByokError(Exception):
    """code: invalid_key · no_access · rate_limited · insufficient_balance · provider_error · not_configured"""
    MESSAGES = {
        "invalid_key": "Google did not accept this Gemini API key. Check it, or create a new key at "
                       "aistudio.google.com.",
        "no_access": "Google says this Gemini API key cannot use the model the app needs. Check the key's project "
                     "and permissions.",
        "rate_limited": "Google says your Gemini key is at its rate limit or quota. Wait a minute and try again.",
        "insufficient_balance": "Your Gemini key's Google project has no billing or credit set up. Add it at "
                                "aistudio.google.com, then try again.",
        "provider_error": "Google is not responding right now. Try again in a few minutes.",
        "not_configured": "Your own Gemini key is not set up. Add it under Pricing → Use my own AI key.",
    }

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code
        self.message = self.MESSAGES[code]


@dataclass(frozen=True)
class Sealed:
    ciphertext: bytes
    nonce: bytes
    key_version: int
    last4: str


class Vault:
    """AES-256-GCM with versioned keys: BYOK_ENCRYPTION_KEY (current) and optional
    BYOK_ENCRYPTION_KEY_PREVIOUS for reading keys stored before a rotation."""

    def __init__(self, keys: dict[int, bytes], current: int):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        self._aes = {v: AESGCM(k) for v, k in keys.items()}
        self.current = current

    @classmethod
    def from_secrets(cls, current_b64: str, previous_b64: str = "", version: int = 1) -> "Vault | None":
        if not current_b64:
            return None
        keys = {version: _key(current_b64)}
        if previous_b64:
            keys[version - 1] = _key(previous_b64)
        return cls(keys, version)

    def seal(self, clinician_id: str, api_key: str) -> Sealed:
        nonce = os.urandom(12)
        ct = self._aes[self.current].encrypt(nonce, api_key.encode(), str(clinician_id).encode())
        return Sealed(ct, nonce, self.current, api_key[-4:])

    def open(self, clinician_id: str, ciphertext: bytes, nonce: bytes, key_version: int) -> str:
        aes = self._aes.get(key_version)
        if aes is None:
            raise ByokError("not_configured")
        return aes.decrypt(bytes(nonce), bytes(ciphertext), str(clinician_id).encode()).decode()


def _key(b64: str) -> bytes:
    raw = base64.b64decode(b64)
    if len(raw) != 32:
        raise ValueError("BYOK_ENCRYPTION_KEY must be 32 bytes, base64-encoded")
    return raw


def provider_of(api_key: str) -> str | None:
    """'gemini' or 'anthropic' from the key's own shape, or None if it is neither. Only Gemini keys are taken."""
    k = (api_key or "").strip()
    if not (k.isascii() and " " not in k):
        return None
    if k.startswith(ANTHROPIC_PREFIX) and 40 <= len(k) <= 300:
        return "anthropic"
    if k.startswith(GEMINI_PREFIX) and 30 <= len(k) <= 100:
        return "gemini"
    return None


def looks_like_key(api_key: str) -> bool:
    return provider_of(api_key) == "gemini"


def model_for(api_key: str = "", claude_model: str = "") -> str:
    """The approved Gemini model every own key writes with."""
    from . import ai_models
    return next(m["id"] for m in ai_models.APPROVED if m["provider"] == "gemini")


def map_error(exc: Exception, provider: str = "gemini") -> ByokError:
    """A failure of the clinician's key → the clinician-facing reason. Never includes the key."""
    if isinstance(exc, ByokError):
        return exc
    # app.gemini_client.GeminiError, matched by name so this module needs only the standard library.
    if not (type(exc).__name__ == "GeminiError" and isinstance(getattr(exc, "status", None), int)):
        return ByokError("provider_error")            # a timeout or dropped connection on the way to Google
    reason, status = str(exc).lower(), exc.status
    if "billing" in reason or "prepay" in reason or "credit" in reason or status == 402:
        return ByokError("insufficient_balance")
    if "api key" in reason and ("not valid" in reason or "invalid" in reason or "expired" in reason):
        return ByokError("invalid_key")
    if status in (400, 401):
        return ByokError("invalid_key")
    if status in (403, 404):
        return ByokError("no_access")
    if status == 429:
        return ByokError("rate_limited")
    return ByokError("provider_error")


def _gemini_client(api_key: str, model: str):
    from .gemini_client import GeminiClient
    return GeminiClient(api_key, model)


def check_key(api_key: str, claude_model: str = "") -> None:
    """Raises ByokError unless Google accepts the key for the approved Gemini model. No tokens are used."""
    if not looks_like_key(api_key):
        raise ByokError("invalid_key")
    try:
        _gemini_client(api_key, model_for()).check()
    except Exception as e:  # noqa: BLE001 - every failure maps to a reason; the key is never logged
        raise map_error(e) from None
