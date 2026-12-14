"""
Keyvault — the ONE place secrets are read.

Maps the example handover's `keyvault.js` onto the Python backend. No secret is
ever read anywhere else in the code, and no secret is ever logged or returned in
a response. In production these come from Google Secret Manager (mounted as env
vars by Cloud Run); in local dev they come from a .env file (see .env.example).

If a required secret is missing, the app fails fast at startup with a clear
message rather than limping on and leaking a 500 later.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

REQUIRED = ["ANTHROPIC_API_KEY", "CLAUDE_MODEL", "DATABASE_URL", "SUPABASE_JWKS_URL"]
# With MODEL_PROVIDER=gemini the platform model is Gemini, so these replace ANTHROPIC_API_KEY/CLAUDE_MODEL
# (only GEMINI_MODEL when GEMINI_VERTEX_PROJECT makes Gemini keyless).
GEMINI_REQUIRED = ["GEMINI_API_KEY", "GEMINI_MODEL"]
OPTIONAL = {
    "SKILL_DIR": "skill/clinical-assist",
    "ICD_RELEASE": "2025-01",
    "WHO_ICD_CLIENT_ID": "",
    "WHO_ICD_CLIENT_SECRET": "",
    "DAILY_TURN_LIMIT": "40",
    "DEV_MODE": "0",
    "SUPABASE_PUBLISHABLE_KEY": "",   # public by design; only the web admin page uses it
    "CONSULTATION_ENABLED": "",       # guided consultation: "1" on, "0" off; default on in DEV_MODE only
    # Payments and "use my own Anthropic key" (both optional; the features stay unavailable without them).
    "RAZORPAY_KEY_ID": "",            # public by design (the app's checkout uses it)
    "RAZORPAY_KEY_SECRET": "",
    "RAZORPAY_WEBHOOK_SECRET": "",
    "FUNNEL_WEBHOOK_SECRET": "",      # POST /v1/webhooks/purchase (plans bought in a funnel); unset = switched off
    "GOOGLE_OAUTH_CLIENT_ID": "",     # Google Calendar + Meet for bookings (OAuth web client); unset = not offered
    "GOOGLE_OAUTH_CLIENT_SECRET": "", # secret: Secret Manager only
    "BYOK_ENCRYPTION_KEY": "",        # 32 random bytes, base64: `openssl rand -base64 32`
    "BYOK_ENCRYPTION_KEY_PREVIOUS": "",  # the old key during a rotation, so stored keys still open
    "BYOK_KEY_VERSION": "1",          # +1 on every rotation
    # Calendar and public booking (optional; booking stays unavailable without the encryption key).
    "BOOKING_ENCRYPTION_KEY": "",     # 32 random bytes, base64: seals clients' first name + email
    "PUBLIC_BASE_URL": "",            # e.g. https://book.yourcounselor.in; default: this server's own address
    "SMTP_HOST": "",                  # email for booking notices; unset = notices are recorded, not sent
    "SMTP_PORT": "587",
    "SMTP_USERNAME": "",
    "SMTP_PASSWORD": "",
    "SMTP_FROM": "",                  # e.g. "YourCounselor <bookings@yourcounselor.in>"
    "CRON_TOKEN": "",                 # lets Cloud Scheduler trigger reminder delivery
    # Which AI writes the replies: "anthropic" (default, the pinned Claude model) or "gemini".
    # Switching for clinicians is a model change (CLAUDE.md rule 3): evals + clinician sign-off first.
    "MODEL_PROVIDER": "anthropic",
    "GEMINI_API_KEY": "",
    "GEMINI_MODEL": "",
    # Keyless Gemini (recommended): Vertex AI in this Google Cloud project, called as the Cloud Run service
    # account. Not a secret (a project id). When set, Gemini never uses an API key.
    "GEMINI_VERTEX_PROJECT": "",
    "GEMINI_VERTEX_LOCATION": "global",
}
_MASK = 4  # show only the last N chars of any secret when describing config


@dataclass(frozen=True)
class Config:
    anthropic_api_key: str
    claude_model: str
    database_url: str
    supabase_jwks_url: str
    skill_dir: str
    icd_release: str
    who_icd_client_id: str
    who_icd_client_secret: str
    daily_turn_limit: int
    dev_mode: bool
    supabase_publishable_key: str = ""
    consultation_enabled: bool = False
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    funnel_webhook_secret: str = ""
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    byok_encryption_key: str = ""
    byok_encryption_key_previous: str = ""
    byok_key_version: int = 1
    booking_encryption_key: str = ""
    public_base_url: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    cron_token: str = ""
    model_provider: str = "anthropic"
    gemini_api_key: str = ""
    gemini_model: str = ""
    gemini_vertex_project: str = ""
    gemini_vertex_location: str = "global"

    @property
    def gemini_vertex(self) -> tuple[str, str] | None:
        """(project, location) when Gemini runs keyless on Vertex AI, else None."""
        return (self.gemini_vertex_project, self.gemini_vertex_location or "global") if self.gemini_vertex_project else None

    @property
    def platform_model(self) -> str:
        return self.gemini_model if self.model_provider == "gemini" else self.claude_model

    @property
    def email_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_from)

    @property
    def razorpay_configured(self) -> bool:
        return bool(self.razorpay_key_id and self.razorpay_key_secret and self.razorpay_webhook_secret)

    @property
    def icd_enabled(self) -> bool:
        return bool(self.who_icd_client_id and self.who_icd_client_secret)

    def public(self) -> dict:
        """Safe to log or return from /healthz — never contains secret values."""
        return {
            "claude_model": self.claude_model,
            "model_provider": self.model_provider,
            "gemini_configured": bool((self.gemini_api_key or self.gemini_vertex_project) and self.gemini_model),
            "gemini_keyless": bool(self.gemini_vertex_project),
            "skill_dir": self.skill_dir,
            "icd_release": self.icd_release,
            "icd_enabled": self.icd_enabled,
            "dev_mode": self.dev_mode,
            "consultation_enabled": self.consultation_enabled,
            "payments_configured": self.razorpay_configured,
            "byok_configured": bool(self.byok_encryption_key),
            "booking_configured": bool(self.booking_encryption_key),
            "email_configured": self.email_configured,
            "database": _host_only(self.database_url),
        }


def _host_only(dsn: str) -> str:
    # postgresql://user:pw@host:5432/db  ->  host:5432/db  (no credentials)
    try:
        return dsn.split("@", 1)[1] if "@" in dsn else "configured"
    except Exception:
        return "configured"


def load_config() -> Config:
    provider = (os.environ.get("MODEL_PROVIDER") or "anthropic").strip().lower()
    if provider not in ("anthropic", "gemini"):
        raise RuntimeError("MODEL_PROVIDER must be 'anthropic' or 'gemini'.")
    gemini_needs = ["GEMINI_MODEL"] if os.environ.get("GEMINI_VERTEX_PROJECT") else GEMINI_REQUIRED
    required = REQUIRED if provider == "anthropic" else \
        [k for k in REQUIRED if k not in ("ANTHROPIC_API_KEY", "CLAUDE_MODEL")] + gemini_needs
    missing = [k for k in required if not os.environ.get(k)]
    dev = os.environ.get("DEV_MODE", "0") == "1"
    if missing and not dev:
        raise RuntimeError(
            "Missing required secrets: " + ", ".join(missing) +
            ". Set them (Secret Manager in prod, .env in dev) — see .env.example. "
            "For a keyless local smoke test set DEV_MODE=1 (uses a fake model)."
        )
    g = lambda k: os.environ.get(k, OPTIONAL.get(k, ""))
    return Config(
        anthropic_api_key=g("ANTHROPIC_API_KEY"),
        claude_model=g("CLAUDE_MODEL") or "claude-opus-5-5",
        database_url=g("DATABASE_URL"),
        supabase_jwks_url=g("SUPABASE_JWKS_URL"),
        skill_dir=g("SKILL_DIR"),
        icd_release=g("ICD_RELEASE"),
        who_icd_client_id=g("WHO_ICD_CLIENT_ID"),
        who_icd_client_secret=g("WHO_ICD_CLIENT_SECRET"),
        daily_turn_limit=int(g("DAILY_TURN_LIMIT") or "40"),
        dev_mode=dev,
        supabase_publishable_key=g("SUPABASE_PUBLISHABLE_KEY"),
        consultation_enabled=(g("CONSULTATION_ENABLED") or ("1" if dev else "0")) == "1",
        razorpay_key_id=g("RAZORPAY_KEY_ID"),
        razorpay_key_secret=g("RAZORPAY_KEY_SECRET"),
        razorpay_webhook_secret=g("RAZORPAY_WEBHOOK_SECRET"),
        funnel_webhook_secret=g("FUNNEL_WEBHOOK_SECRET"),
        google_oauth_client_id=g("GOOGLE_OAUTH_CLIENT_ID"),
        google_oauth_client_secret=g("GOOGLE_OAUTH_CLIENT_SECRET"),
        byok_encryption_key=g("BYOK_ENCRYPTION_KEY"),
        byok_encryption_key_previous=g("BYOK_ENCRYPTION_KEY_PREVIOUS"),
        byok_key_version=int(g("BYOK_KEY_VERSION") or "1"),
        booking_encryption_key=g("BOOKING_ENCRYPTION_KEY"),
        public_base_url=g("PUBLIC_BASE_URL").rstrip("/"),
        smtp_host=g("SMTP_HOST"),
        smtp_port=int(g("SMTP_PORT") or "587"),
        smtp_username=g("SMTP_USERNAME"),
        smtp_password=g("SMTP_PASSWORD"),
        smtp_from=g("SMTP_FROM"),
        cron_token=g("CRON_TOKEN"),
        model_provider=provider,
        gemini_api_key=g("GEMINI_API_KEY"),
        gemini_model=g("GEMINI_MODEL"),
        gemini_vertex_project=g("GEMINI_VERTEX_PROJECT").strip(),
        gemini_vertex_location=(g("GEMINI_VERTEX_LOCATION") or "global").strip(),
    )
