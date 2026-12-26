"""
"Use my Anthropic API key" (BYOK): storing, checking and using a clinician's own key.

  * The key is encrypted with AES-256-GCM before it is stored. The encryption key comes from
    Secret Manager (BYOK_ENCRYPTION_KEY, 32 bytes, base64) and is versioned so it can be rotated;
    the clinician's id is bound in as associated data, so a stored key cannot be moved to
    another account.
  * No endpoint ever returns the key: only its last 4 characters and whether it works.
  * The key is checked with a cheap call (reading the pinned model's details: no tokens used)
    before it is saved, and the report call uses the same pinned model as the platform.
  * If the clinician's key fails, the error says why; the platform key is never used instead.
"""
from __future__ import annotations

import base64
import os
from dataclasses import dataclass

KEY_PREFIX = "sk-ant-"          # Anthropic
GEMINI_PREFIX = "AIza"          # Google AI Studio (Gemini API) keys
PROVIDERS = {"gemini": "Google", "anthropic": "Anthropic"}


class ByokError(Exception):
    """code: invalid_key · no_access · rate_limited · insufficient_balance · provider_error · not_configured"""
    MESSAGES = {
        "invalid_key": "{p} did not accept this API key. Check it, or create a new key at {site}.",
        "no_access": "This API key cannot use the model the app needs. Check the key's project and permissions.",
        "rate_limited": "Your {p} account is at its rate limit or quota. Wait a minute and try again.",
        "insufficient_balance": "Your {p} account has too little credit or no billing set up. Add it at {site}, "
                                "then try again.",
        "provider_error": "{p} is not responding right now. Try again in a few minutes.",
        "not_configured": "Your own API key is not set up. Add it under Pricing → Use my own AI key.",
    }
    SITES = {"gemini": "aistudio.google.com", "anthropic": "console.anthropic.com"}

    def __init__(self, code: str, provider: str = "anthropic"):
        super().__init__(code)
        self.code, self.provider = code, provider if provider in PROVIDERS else "anthropic"
        self.message = self.MESSAGES[code].format(p=PROVIDERS[self.provider], site=self.SITES[self.provider])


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
    """'gemini' or 'anthropic' from the key's own shape, or None if it is neither."""
    k = (api_key or "").strip()
    if not (k.isascii() and " " not in k):
        return None
    if k.startswith(KEY_PREFIX) and 40 <= len(k) <= 300:
        return "anthropic"
    if k.startswith(GEMINI_PREFIX) and 30 <= len(k) <= 100:
        return "gemini"
    return None


def looks_like_key(api_key: str) -> bool:
    return provider_of(api_key) is not None


def model_for(api_key: str, claude_model: str) -> str:
    """The model this key writes with: the approved Gemini model, or the pinned Claude model."""
    if provider_of(api_key) == "gemini":
        from . import ai_models
        return next(m["id"] for m in ai_models.APPROVED if m["provider"] == "gemini")
    return claude_model


def _gemini_error(exc) -> ByokError:
    reason, status = str(exc).lower(), exc.status
    if "billing" in reason or "prepay" in reason or "credit" in reason or status == 402:
        return ByokError("insufficient_balance", "gemini")
    if "api key" in reason and ("not valid" in reason or "invalid" in reason or "expired" in reason):
        return ByokError("invalid_key", "gemini")
    if status in (400, 401):
        return ByokError("invalid_key", "gemini")
    if status in (403, 404):
        return ByokError("no_access", "gemini")
    if status == 429:
        return ByokError("rate_limited", "gemini")
    return ByokError("provider_error", "gemini")


def map_error(exc: Exception, provider: str = "anthropic") -> ByokError:
    """A provider exception → the clinician-facing reason, naming the key's provider. Never includes the key."""
    if isinstance(exc, ByokError):
        return exc
    # app.gemini_client.GeminiError, matched by name so this module needs only the standard library.
    if type(exc).__name__ == "GeminiError" and isinstance(getattr(exc, "status", None), int):
        return _gemini_error(exc)
    if provider == "gemini":            # a timeout or dropped connection on the way to Google
        return ByokError("provider_error", "gemini")
    import anthropic
    if isinstance(exc, anthropic.AuthenticationError):
        return ByokError("invalid_key")
    if isinstance(exc, (anthropic.PermissionDeniedError, anthropic.NotFoundError)):
        return ByokError("no_access")
    if isinstance(exc, anthropic.RateLimitError):
        return ByokError("rate_limited")
    if isinstance(exc, anthropic.BadRequestError) and "credit balance" in str(getattr(exc, "message", "")).lower():
        return ByokError("insufficient_balance")
    if isinstance(exc, anthropic.APIStatusError) and exc.status_code == 402:
        return ByokError("insufficient_balance")
    return ByokError("provider_error", provider)


def _gemini_client(api_key: str, model: str):
    from .gemini_client import GeminiClient
    return GeminiClient(api_key, model)


def check_key(api_key: str, claude_model: str) -> None:
    """Raises ByokError unless the provider accepts the key for its model. No tokens are used."""
    model = model_for(api_key, claude_model)
    if provider_of(api_key) == "gemini":
        try:
            _gemini_client(api_key, model).check()
        except Exception as e:  # noqa: BLE001 - every failure maps to a reason; the key is never logged
            raise map_error(e, "gemini") from None
        return
    import anthropic
    client = anthropic.Anthropic(api_key=api_key, max_retries=1, timeout=20)
    try:
        client.models.retrieve(model)
    except Exception as e:  # noqa: BLE001 - every failure maps to a reason; the key is never logged
        raise map_error(e) from None
