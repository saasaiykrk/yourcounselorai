"""LinkedIn outreach list for the web admin (docs/OUTREACH.md). Off unless OUTREACH_ENABLED=1."""
from __future__ import annotations

import os


def build(cfg, conn_factory):
    """The outreach service, or None when it is switched off. Dev mode keeps everything in memory."""
    if os.environ.get("OUTREACH_ENABLED") != "1":
        return None
    from .crm import Crm
    from .service import OutreachService
    from .store import DbStore, MemoryStore
    return OutreachService(MemoryStore() if cfg.dev_mode else DbStore(conn_factory), Crm.from_env())
