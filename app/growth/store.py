"""
Growth Studio storage. `DbStore` reads and writes Postgres (migration 021); `MemoryStore` keeps the same data in
memory for DEV_MODE and tests. Both have the same methods.
"""
from __future__ import annotations

import json
import threading

IMAGES = ("photo", "logo")


class MemoryStore:
    def __init__(self):
        self._lock = threading.Lock()
        self._enabled = False
        self._kits: dict[str, dict] = {}
        self.guard_log: list[dict] = []
        self.ai_calls: list[dict] = []

    def enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, on: bool, admin_id) -> None:
        self._enabled = on

    def get_kit(self, cid) -> dict:
        with self._lock:
            row = self._kits.get(str(cid))
            return _view(row) if row else _view(None)

    def save_kit(self, cid, kit: dict) -> None:
        with self._lock:
            self._kits.setdefault(str(cid), _empty())["kit"] = dict(kit)

    def set_image(self, cid, which: str, data: bytes | None, mime: str | None) -> int:
        with self._lock:
            row = self._kits.setdefault(str(cid), _empty())
            row[which], row[which + "_type"] = data, mime
            row[which + "_version"] += 1
            return row[which + "_version"]

    def image(self, cid, which: str) -> tuple[bytes, str] | None:
        with self._lock:
            row = self._kits.get(str(cid))
            return (row[which], row[which + "_type"]) if row and row.get(which) else None

    def log_guard(self, cid, kind: str, entries: list[tuple[str, str]], rules_version: str) -> None:
        with self._lock:
            self.guard_log += [{"clinician_id": str(cid), "kind": kind, "rule": rule, "action": action,
                                "rules_version": rules_version} for rule, action in entries]

    def log_ai_call(self, entry: dict) -> None:
        with self._lock:
            self.ai_calls.append(dict(entry))


class DbStore:
    """Postgres (app/db.py's connection pool)."""

    def __init__(self, conn):
        self._conn = conn

    def enabled(self) -> bool:
        with self._conn() as c:
            row = c.execute("select enabled from growth_settings where id=1").fetchone()
        return bool(row and row["enabled"])

    def set_enabled(self, on: bool, admin_id) -> None:
        with self._conn() as c, c.transaction():
            c.execute("""insert into growth_settings (id, enabled, updated_by, updated_at) values (1,%s,%s,now())
                         on conflict (id) do update set enabled=excluded.enabled, updated_by=excluded.updated_by,
                           updated_at=now()""", (on, str(admin_id)))
            c.execute("""insert into admin_audit (actor_id, action, target_id, detail)
                         values (%s,'growth_switch',null,%s)""", (str(admin_id), json.dumps({"on": on})))

    def get_kit(self, cid) -> dict:
        with self._conn() as c:
            row = c.execute("""select kit, photo is not null as has_photo, photo_version,
                                      logo is not null as has_logo, logo_version
                               from growth_brand_kits where clinician_id=%s""", (str(cid),)).fetchone()
        if not row:
            return _view(None)
        return {"kit": row["kit"] or {}, "has_photo": row["has_photo"], "photo_version": row["photo_version"],
                "has_logo": row["has_logo"], "logo_version": row["logo_version"]}

    def save_kit(self, cid, kit: dict) -> None:
        with self._conn() as c:
            c.execute("""insert into growth_brand_kits (clinician_id, kit) values (%s,%s)
                         on conflict (clinician_id) do update set kit=excluded.kit, updated_at=now()""",
                      (str(cid), json.dumps(kit)))

    def set_image(self, cid, which: str, data: bytes | None, mime: str | None) -> int:
        assert which in IMAGES
        with self._conn() as c:
            row = c.execute(
                f"""insert into growth_brand_kits (clinician_id, {which}, {which}_type, {which}_version)
                    values (%s,%s,%s,1)
                    on conflict (clinician_id) do update set {which}=excluded.{which},
                      {which}_type=excluded.{which}_type, {which}_version=growth_brand_kits.{which}_version + 1,
                      updated_at=now()
                    returning {which}_version as v""", (str(cid), data, mime)).fetchone()
        return row["v"]

    def image(self, cid, which: str) -> tuple[bytes, str] | None:
        assert which in IMAGES
        with self._conn() as c:
            row = c.execute(f"select {which} as data, {which}_type as mime from growth_brand_kits where clinician_id=%s",
                            (str(cid),)).fetchone()
        return (bytes(row["data"]), row["mime"]) if row and row["data"] else None

    def log_guard(self, cid, kind: str, entries: list[tuple[str, str]], rules_version: str) -> None:
        """Rule ids and actions only (migration 022); never content."""
        if not entries:
            return
        with self._conn() as c:
            c.cursor().executemany(
                """insert into growth_guard_log (clinician_id, kind, rule, action, rules_version)
                   values (%s,%s,%s,%s,%s)""", [(str(cid), kind, rule, action, rules_version) for rule, action in entries])

    def log_ai_call(self, e: dict) -> None:
        """Prompt, versions, model, tokens and time only (migration 023); never text."""
        with self._conn() as c:
            c.execute("""insert into growth_ai_calls (clinician_id, skill, skill_version, model, ok, input_tokens,
                           output_tokens, latency_ms) values (%s,%s,%s,%s,%s,%s,%s,%s)""",
                      (str(e["clinician_id"]) if e.get("clinician_id") else None, e["skill"], e["skill_version"],
                       str(e.get("model", "unknown"))[:80], bool(e.get("ok")), int(e.get("input_tokens", 0)),
                       int(e.get("output_tokens", 0)), int(e.get("latency_ms", 0))))


def _empty() -> dict:
    return {"kit": {}, "photo": None, "photo_type": None, "photo_version": 0,
            "logo": None, "logo_type": None, "logo_version": 0}


def _view(row: dict | None) -> dict:
    row = row or _empty()
    return {"kit": dict(row["kit"]), "has_photo": row["photo"] is not None, "photo_version": row["photo_version"],
            "has_logo": row["logo"] is not None, "logo_version": row["logo_version"]}
