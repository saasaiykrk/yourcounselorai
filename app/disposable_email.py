"""Throwaway email addresses (mailinator.com and the like), refused for webinar demo codes (owner, 28 Dec 2026), so
one person can't collect demo after demo with made-up addresses. The list is app/data/disposable_email_domains.txt
(public domain; see its header). Standard library only. Never logs the address."""
from __future__ import annotations

import pathlib
from functools import lru_cache

LIST = pathlib.Path(__file__).resolve().parent / "data" / "disposable_email_domains.txt"


@lru_cache(maxsize=1)
def domains() -> frozenset[str]:
    if not LIST.exists():
        return frozenset()
    return frozenset(line.strip().lower() for line in LIST.read_text(encoding="utf-8").splitlines()
                     if line.strip() and not line.startswith("#"))


def is_disposable(email: str | None) -> bool:
    """True for an address at a listed domain or any subdomain of one (x.mailinator.com)."""
    domain = (email or "").rsplit("@", 1)[-1].strip().lower().rstrip(".")
    if not domain or "@" not in (email or ""):
        return False
    parts = domain.split(".")
    listed = domains()
    return any(".".join(parts[i:]) in listed for i in range(len(parts) - 1))
