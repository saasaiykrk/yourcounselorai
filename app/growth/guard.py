"""
Growth Studio's Ethics Guard (growth-studio-kit/phase-1/P1-12; rules in app/growth/rules/).

The inspector for counsellor marketing content (PLAN.md, conflict 5): every script, caption, handout, lead page,
Google description, Google post and review reply passes `check()` before it is shown or exported. A BLOCK stops
export until the text is fixed; a WARN is a note the counsellor may dismiss. The rules are owner-approved
marketing rules (CLAUDE.md, "Growth Studio"); the counsellor approves every piece before export. Never weaken a check
to make content pass: add a failing test first and make the narrowest fix.

Deterministic layer only (fast, no model): phrase lists and patterns from guard-lists.json (English, Hindi,
Hinglish), length limits, Google-specific rules, the crisis line on sensitive topics, crisis numbers only from the
register (app/growth/crisis.py), the mandatory handout disclaimer, and the identifier cleaner (app/deid.py) with the
counsellor's own public details masked first. The AI check for subtle problems is added with the AI core (P1-02).

Identifier values are never returned or logged (CLAUDE.md rule 5): only their types and counts.
"""
from __future__ import annotations

import json
import pathlib
import re
from dataclasses import asdict, dataclass, field
from functools import lru_cache

from .. import deid
from . import crisis

LISTS = pathlib.Path(__file__).resolve().parent / "rules" / "guard-lists.json"
KINDS = ("script", "caption", "handout", "lead_page", "bio", "gmb_description", "gmb_post", "review_reply")
_LETTER = r"\wऀ-ॿ"            # word characters, Devanagari letters and marks included
_CRISIS_WORDS = re.compile(r"(helpline|crisis|tele-?manas|call|dial|emergency|हेल्पलाइन|कॉल|संकट)", re.I)


@dataclass
class Finding:
    rule: str
    level: str           # "block" | "warn"
    field: str
    message: str
    fix: str
    match: str | None = None      # the phrase that matched (never an identifier value)


@dataclass
class Result:
    rules_version: str
    blocks: list[Finding] = field(default_factory=list)
    warnings: list[Finding] = field(default_factory=list)

    @property
    def block(self) -> bool:
        return bool(self.blocks)

    def to_json(self) -> dict:
        return {"block": self.block, "rules_version": self.rules_version,
                "blocks": [asdict(f) for f in self.blocks], "warnings": [asdict(f) for f in self.warnings]}


def _phrase_re(phrase: str) -> re.Pattern:
    body = r"\s+".join(re.escape(w) for w in phrase.split())
    return re.compile(rf"(?<![{_LETTER}]){body}(?![{_LETTER}])", re.I)


@lru_cache(maxsize=1)
def rules() -> dict:
    data = json.loads(LISTS.read_text(encoding="utf-8"))

    def compile_rule(r: dict) -> dict:
        return {**r, "_res": [_phrase_re(p) for p in r.get("phrases", [])] +
                             [re.compile(p, re.I) for p in r.get("patterns", [])]}
    data["_block"] = [compile_rule(r) for r in data["block"]]
    data["_warn"] = [compile_rule(r) for r in data["warn"]]
    data["_review"] = compile_rule(data["review_reply_block"])
    data["_phone"] = re.compile(data["gmb_post_no_phone_pattern"])
    data["_url"] = re.compile(data["gmb_description_no_url_pattern"], re.I)
    return data


def _first_match(rule: dict, text: str) -> str | None:
    for rx in rule["_res"]:
        m = rx.search(text)
        if m:
            return m.group(0)
    return None


def _mask(text: str, brand: dict) -> str:
    """The counsellor's own public details are not client identifiers: hide them from the cleaner."""
    values = [brand.get(k) for k in ("display_name", "whatsapp", "instagram_handle", "booking_url", "website_url",
                                     "facebook_url", "youtube_url", "google_maps_url", "city", "qualification",
                                     "registration_no")]
    if brand.get("whatsapp"):
        digits = re.sub(r"\D", "", brand["whatsapp"])
        values += [digits, digits[-10:], "+" + digits]
    if brand.get("instagram_handle"):
        values.append("@" + brand["instagram_handle"])
    for v in sorted((v for v in values if isinstance(v, str) and len(v) >= 3), key=len, reverse=True):
        text = re.sub(re.escape(v), "the counsellor", text, flags=re.I)
    return text


def check(kind: str, fields: dict[str, str], *, sensitive: bool = False, hook_family: str | None = None,
          language: str = "en", brand: dict | None = None) -> Result:
    """Checks every text field of one piece of content. `fields` names its parts (hook, spoken, on_screen, caption,
    end_card, next_step_panel, disclaimer, text, …); `brand` is the counsellor's Brand Kit."""
    if kind not in KINDS:
        raise ValueError(f"unknown content kind: {kind}")
    brand = brand or {}
    r = rules()
    out = Result(rules_version=r["version"])
    texts = {k: v for k, v in fields.items() if isinstance(v, str) and v.strip()}

    for name, text in texts.items():
        # 1. Client identifiers (the consult cleaner), the counsellor's own details masked first.
        found = deid.find_identifiers(_mask(text, brand))
        if found:
            counts: dict[str, int] = {}
            for f in found:
                counts[f.type] = counts.get(f.type, 0) + 1
            out.blocks.append(Finding("1.identifiers", "block", name,
                                      "Possible client information: " + ", ".join(f"{n} {t.lower()}" for t, n in
                                                                                   sorted(counts.items())) + ".",
                                      "Remove names, numbers and other details that could identify anyone."))
        # 2-5. Phrase lists.
        for rule in r["_block"]:
            m = _first_match(rule, text)
            if m:
                out.blocks.append(Finding(rule["rule"], "block", name, rule["message"], rule["fix"], m))
        if kind == "review_reply":
            m = _first_match(r["_review"], text)
            if m:
                rv = r["_review"]
                out.blocks.append(Finding(rv["rule"], "block", name, rv["message"], rv["fix"], m))
        for rule in r["_warn"]:
            m = _first_match(rule, text)
            if m:
                out.warnings.append(Finding(rule["rule"], "warn", name, rule["message"], rule["fix"], m))
        # Crisis numbers only from the register (or the counsellor's own number).
        own = re.sub(r"\D", "", brand.get("whatsapp") or "")
        allowed = {own, own[-10:]} if own else set()
        for sentence in re.split(r"(?<=[.!?।])\s+", text):
            if _CRISIS_WORDS.search(sentence):
                bad = crisis.unknown_numbers(sentence, allowed)
                if bad:
                    out.blocks.append(Finding("4.crisis_number", "block", name,
                                              "A helpline number that is not in the approved crisis register.",
                                              "Use the crisis line YourCounselor adds; never type a helpline number."))
                    # No match shown: the number might be a client's (CLAUDE.md rule 5).
                    break

    # Length and platform limits.
    limit = r["limits"].get(kind)
    for name in ("text", "caption"):
        if limit and name in texts and len(texts[name]) > limit:
            out.blocks.append(Finding("platform.length", "block", name,
                                      f"Too long: {len(texts[name])} characters (at most {limit}).",
                                      "Shorten it."))
    if kind == "gmb_post" and any(r["_phone"].search(t) for t in texts.values()):
        out.blocks.append(Finding("platform.gmb_phone", "block", "text",
                                  "Google posts with a phone number can be rejected.",
                                  "Remove the number; use the Call or Book button instead."))
    if kind == "gmb_description" and any(r["_url"].search(t) for t in texts.values()):
        out.blocks.append(Finding("platform.gmb_url", "block", "text", "Google descriptions may not contain links.",
                                  "Remove the link; add your website in the profile's website field."))

    # Sensitive topics: the crisis line where it must be, and no shocking or challenge hooks.
    if sensitive:
        s = r["sensitive"]
        line_number = crisis.main_number(brand.get("country"))
        for name in s["crisis_fields"].get(kind, []):
            if line_number not in texts.get(name, ""):
                out.blocks.append(Finding("4.crisis_line", "block", name, s["message"], s["fix"]))
        if hook_family in s["forbidden_hook_families"]:
            out.blocks.append(Finding("4.hook_family", "block", "hook", s["hook_message"], s["hook_fix"], hook_family))

    # The mandatory disclaimer, exactly as written, with the counsellor's name and the crisis line.
    if kind in r["disclaimer_kinds"]:
        want = (crisis.disclaimer(brand.get("display_name", ""), language, brand.get("country"))
                if brand.get("display_name") else None)
        if not want or " ".join(texts.get("disclaimer", "").split()) != want:
            out.blocks.append(Finding("6.disclaimer", "block", "disclaimer", "The mandatory disclaimer is missing or changed.",
                                      "Keep the disclaimer exactly as YourCounselor writes it."))
    return out


def rules_text() -> str:
    """ethics-guard.md, for the generation prompts (P1-02). Never sent to the app."""
    return crisis.GUARD_RULES.read_text(encoding="utf-8")
