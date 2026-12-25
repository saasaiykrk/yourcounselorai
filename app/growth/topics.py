"""
Growth Studio, step 4: topic banks and "Today's 5" (growth-studio-kit/phase-1/P1-03).

1,200 core topics (8 specialties × 150) in app/growth/rules/topic-banks/*.csv, loaded and checked at start-up. Each
topic carries 4 points that the script and the free guide are built from.

Owner's decision (CLAUDE.md "Growth Studio", 13 December 2026): topics are available to counsellors, and each
counsellor confirms a topic's 4 points before using it (a sensitive topic needs a second confirmation: crisis line
and safe-messaging rules apply). An admin can hide any topic for everyone at once. Everything made from a topic still
passes the Ethics Guard, which adds the crisis line requirement for sensitive topics.

Pure functions (no database, no web framework), tested with the standard library.
"""
from __future__ import annotations

import csv
import hashlib
import pathlib
import random
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache

from . import core

BANKS = pathlib.Path(__file__).resolve().parent / "rules" / "topic-banks"
EASY_TOOLS = ("checklist", "template")          # "easy win" tools
REUSE_DAYS, BALANCE_DAYS, CITY_DAYS = 90, 30, 7


class TopicBankError(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__(problems[0] if problems else "invalid topic bank")
        self.problems = problems


POINT_MAX = 48                  # a point's length: it must fit the reel, the teleprompter and the free guide


def writable(t: "Topic", language: str) -> bool:
    """A topic can be written in its own languages and in every extra language (owner, 25 Dec 2026): the topic banks
    are written for English, Hindi and Hinglish; the script engine writes the others from them."""
    from .languages import is_extra
    return language in t.languages or is_extra(language)


@dataclass(frozen=True)
class Topic:
    id: str
    specialty_id: str
    pillar: str
    title: str
    audience: str
    pain: str
    points: tuple[str, str, str, str]
    tool_type: str
    keyword_suggestion: str
    sensitive: bool
    hook_families: tuple[str, ...]
    languages: tuple[str, ...]
    status: str
    version: int

    def view(self) -> dict:
        return {"id": self.id, "specialty_id": self.specialty_id, "pillar": self.pillar, "title": self.title,
                "audience": self.audience, "pain": self.pain, "points": list(self.points),
                "tool_type": self.tool_type, "keyword_suggestion": self.keyword_suggestion,
                "sensitive": self.sensitive, "hook_families": list(self.hook_families),
                "languages": list(self.languages), "version": self.version}


def hook_families() -> dict[str, dict]:
    return {f["id"]: f for f in core.data("hook-families")["families"]}


def parse_rows(rows: list[dict], source: str = "") -> list[Topic]:
    """CSV rows → topics, checked against topic.schema.json and the bank rules: 4 points, known specialty and tool,
    keyword 3-10 capital letters and unique inside its specialty, unique ids, and only gentle hook families
    (storytelling, retention, hppc) on sensitive topics. Raises TopicBankError with every problem."""
    from .brand import SPECIALTIES
    families = hook_families()
    schema = core.schema("topic")
    problems: list[str] = []
    out: list[Topic] = []
    seen_ids: set[str] = set()
    keywords: dict[tuple[str, str], str] = {}
    for n, r in enumerate(rows, start=2):
        where = f"{source}:{n}"
        points = [(r.get(f"point_{i}") or "").strip() for i in range(1, 5)]
        record = {"id": (r.get("id") or "").strip(), "specialty_id": (r.get("specialty_id") or "").strip(),
                  "pillar": (r.get("pillar") or "").strip(), "title": (r.get("title") or "").strip(),
                  "audience": (r.get("audience") or "").strip(), "pain": (r.get("pain") or "").strip(),
                  "points": [p for p in points if p], "tool_type": (r.get("tool_type") or "").strip(),
                  "keyword_suggestion": (r.get("keyword_suggestion") or "").strip(),
                  "sensitive": (r.get("sensitive") or "").strip().lower() == "yes",
                  "hook_families": [h for h in (r.get("hook_families") or "").split(";") if h],
                  "languages": [x for x in (r.get("languages") or "").split(";") if x],
                  "status": (r.get("status") or "draft").strip() or "draft",
                  "version": int(r.get("version") or 1)}
        bad = core.validate(record, schema)
        if bad:
            problems += [f"{where} {p}" for p in bad]
            continue
        if record["specialty_id"] not in SPECIALTIES:
            problems.append(f"{where} unknown specialty {record['specialty_id']}")
        if record["id"] in seen_ids:
            problems.append(f"{where} duplicate id {record['id']}")
        key = (record["specialty_id"], record["keyword_suggestion"])
        if key in keywords:
            problems.append(f"{where} keyword {key[1]} already used by {keywords[key]}")
        unknown = [h for h in record["hook_families"] if h not in families]
        if unknown:
            problems.append(f"{where} unknown hook families {unknown}")
        hooks = [h for h in record["hook_families"] if h in families]
        if record["sensitive"]:
            hooks = [h for h in hooks if families[h]["sensitive_ok"]]      # gentle hooks only
        if not hooks:
            problems.append(f"{where} no usable hook family")
        seen_ids.add(record["id"])
        keywords[key] = record["id"]
        out.append(Topic(record["id"], record["specialty_id"], record["pillar"], record["title"], record["audience"],
                         record["pain"], tuple(record["points"]), record["tool_type"], record["keyword_suggestion"],
                         record["sensitive"], tuple(hooks), tuple(record["languages"]), record["status"],
                         record["version"]))
    if problems:
        raise TopicBankError(problems)
    return out


@lru_cache(maxsize=1)
def bank() -> dict[str, Topic]:
    """Every topic in the shipped CSVs (retired rows dropped), by id."""
    rows: list[Topic] = []
    for path in sorted(BANKS.glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as f:
            rows += parse_rows(list(csv.DictReader(f)), path.name)
    ids = [t.id for t in rows]
    if len(ids) != len(set(ids)):
        raise TopicBankError(["duplicate topic id across banks"])
    return {t.id: t for t in rows if t.status != "retired"}


def search(topics: list[Topic], *, q: str = "", specialty: str | None = None, pillar: str | None = None,
           tool_type: str | None = None, language: str | None = None, sensitive: bool | None = None) -> list[Topic]:
    words = [w for w in re.split(r"\s+", q.lower().strip()) if w]

    def hit(t: Topic) -> bool:
        text = " ".join([t.title, t.pain, t.pillar, *t.points]).lower()
        return all(w in text for w in words)
    return [t for t in topics
            if (not specialty or t.specialty_id == specialty) and (not pillar or t.pillar == pillar)
            and (not tool_type or t.tool_type == tool_type) and (not language or writable(t, language))
            and (sensitive is None or t.sensitive == sensitive) and hit(t)]


@dataclass(frozen=True)
class Use:
    topic_id: str
    hook_family: str | None
    used_at: datetime


def todays_five(topics: list[Topic], *, cid: str, specialties: list[str], languages: list[str], uses: list[Use],
                city_recent: set[str] = frozenset(), trending: set[str] = frozenset(), today: date | None = None,
                now: datetime | None = None) -> list[dict]:
    """Five suggestions for one counsellor, the same all day (P1-03 rotation rules):
    candidates are topics in their specialties and languages they haven't used in 90 days; pillars they used least
    in the last 30 days come first; the mix is 3 evergreen + 1 trending or seasonal (admin's list; evergreen when
    empty) + 1 easy win (checklist or template); each gets a hook family, never the one of their last reel nor
    the same twice in a row; a topic another counsellor in their city used this week asks for a personal line."""
    today = today or date.today()
    now = now or datetime.now(timezone.utc)
    families = hook_families()
    recent = {u.topic_id for u in uses if now - u.used_at < timedelta(days=REUSE_DAYS)}
    pool = [t for t in topics if t.specialty_id in specialties and any(writable(t, lang) for lang in languages)
            and t.id not in recent]
    if not pool:
        return []
    pillar_use: dict[str, int] = {}
    for u in uses:
        t = next((x for x in topics if x.id == u.topic_id), None)
        if t and now - u.used_at < timedelta(days=BALANCE_DAYS):
            pillar_use[t.pillar] = pillar_use.get(t.pillar, 0) + 1
    seed = int(hashlib.sha256(f"{cid}:{today.isoformat()}".encode()).hexdigest()[:12], 16)
    rng = random.Random(seed)
    shuffled = pool[:]
    rng.shuffle(shuffled)
    ranked = sorted(shuffled, key=lambda t: pillar_use.get(t.pillar, 0))     # stable: shuffle breaks ties

    picks: list[tuple[Topic, str]] = []

    def take(pred, why: str) -> None:
        used_pillars = {p.pillar for p, _ in picks}
        for t in ranked:
            if t in [p for p, _ in picks] or not pred(t):
                continue
            if t.pillar in used_pillars and any(x.pillar not in used_pillars and pred(x) and x not in [p for p, _ in picks]
                                               for x in ranked):
                continue                                                         # spread pillars when possible
            picks.append((t, why))
            return

    take(lambda t: t.id in trending, "trending")
    if not picks:
        take(lambda t: True, "evergreen")
    take(lambda t: t.tool_type in EASY_TOOLS, "easy_win")
    while len(picks) < 5 and len(picks) < len(ranked):
        take(lambda t: True, "evergreen")

    last = sorted(uses, key=lambda u: u.used_at)[-1].hook_family if uses else None
    out, previous = [], last
    for i, (t, why) in enumerate(picks):
        options = [h for h in t.hook_families if h != previous and h != last] or list(t.hook_families)
        hook = options[(seed + i) % len(options)]
        previous = hook
        out.append({**t.view(), "why": why, "suggested_hook_family": hook,
                    "suggested_hook_name": families[hook]["name"], "ask_personal_line": t.id in city_recent})
    return out
