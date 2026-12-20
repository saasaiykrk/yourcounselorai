"""Social post scheduler for the web admin (docs/SOCIAL-SCHEDULER.md). Off unless SOCIAL_ENABLED=1."""
from __future__ import annotations

import os


def build(cfg, conn_factory, vault):
    """The scheduler service, or None when it is switched off. Dev mode keeps everything in memory."""
    if os.environ.get("SOCIAL_ENABLED") != "1":
        return None
    from .providers import Networks
    from .service import SocialService, secret_from_env
    if cfg.dev_mode:
        from .storage import MemoryStorage
        from .store import MemoryStore
        store, storage = MemoryStore(), MemoryStorage()
    else:
        bucket = os.environ.get("SOCIAL_BUCKET", "")
        if not bucket:
            return None
        from .storage import GcsStorage
        from .store import DbStore
        store, storage = DbStore(conn_factory), GcsStorage(bucket)
    return SocialService(store, storage, Networks.from_env(), vault, secret_from_env(cfg),
                         tz=os.environ.get("SOCIAL_TIMEZONE", "Asia/Kolkata"))
