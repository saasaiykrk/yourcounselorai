"""
Growth Studio's AI core (growth-studio-kit/phase-1/P1-02): the one way every Growth feature calls the model.

    generate(skill, inputs, schema)          one JSON answer, checked against the kit schema, repaired once
    produce(skill, grader, inputs, schema)   generate → identifier cleaner + Ethics Guard → grade → improve
                                             (pass = average ≥ 9.0 and every score ≥ 8; at most 2 retries;
                                             the best-scoring version is kept)

Rules that hold here:
- The model is the admin's active model (`ModelRouter`, CLAUDE.md rule 3); no model is named in this file.
- Prompts, rules and schemas are files in app/growth/rules/ (owner-approved; CLAUDE.md "Growth Studio"), loaded at
  start-up with their versions; they are never sent to the app.
- Counsellor-typed text (a personal line, an edit) is refused if the identifier cleaner finds anything in it, before
  it reaches the model; every model answer passes the Ethics Guard (which runs the cleaner again) before it is
  returned. Identifier values are never logged or returned (rule 5).
- Every call is logged: skill and rules versions, model, tokens, time; never the text.
"""
from __future__ import annotations

import json
import logging
import pathlib
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache

from .. import deid
from . import crisis, guard

LOG = logging.getLogger(__name__)
# Room for the grader's answer. Thinking models (Gemini 3.x) count their thinking in the same limit: at 1,500 the
# answer was cut off live (15 Dec 2026). A limit is a ceiling, not a charge.
GRADER_MAX_TOKENS = 6000
REPAIRS = 2                     # repair rounds after an answer that breaks the schema
GENERATE_MAX_TOKENS = 8000      # scripts and 2-page guides, with the same room for thinking

RULES = pathlib.Path(__file__).resolve().parent / "rules"
MAX_RETRIES = 2                       # after the first generation (kit P1-02)
PASS_AVERAGE, PASS_MIN = 9.0, 8


class GrowthAIError(RuntimeError):
    """The model gave no usable answer (after the repair retry). `message` is safe to show."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class GrowthOwnKeyError(GrowthAIError):
    """The counsellor's own AI key (BYOK Scale) is missing or failed. Never answered with our key instead.
    `code` as in app/byok.py (invalid_key, no_access, rate_limited, insufficient_balance, provider_error,
    not_configured); `message` names the fix and is safe to show."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class IdentifiersInInput(ValueError):
    """Counsellor-typed text holds possible client information. `counts` is by type only."""

    def __init__(self, counts: dict[str, int]):
        super().__init__("identifiers in input")
        self.counts = counts


# --- skills, schemas and data ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Skill:
    name: str
    version: str
    text: str


@lru_cache(maxsize=None)
def skill(name: str) -> Skill:
    """app/growth/rules/skills/<name>.md with its front-matter version."""
    text = (RULES / "skills" / f"{name}.md").read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    version = re.search(r"^version:\s*(\S+)", m.group(1), re.M).group(1) if m else "unknown"
    return Skill(name, version, text[m.end():] if m else text)


@lru_cache(maxsize=None)
def schema(name: str) -> dict:
    return json.loads((RULES / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def data(name: str) -> dict:
    return json.loads((RULES / "data" / f"{name}.json").read_text(encoding="utf-8"))


def versions() -> dict:
    """Loaded versions, for the admin and the logs."""
    return {"skills": {p.stem: skill(p.stem).version for p in sorted((RULES / "skills").glob("*.md"))},
            "rules": guard.rules()["version"]}


# --- schemas: the model's form and our own check -----------------------------------------------------------
_UNSUPPORTED = ("$schema", "title", "pattern", "minLength", "maxLength", "minItems", "maxItems", "minimum", "maximum")


def api_schema(s: dict) -> dict:
    """The kit schema in the strict form structured output accepts: every object closed with all its properties
    required, no length/count/range/pattern keywords (checked by `validate` instead). A map (additionalProperties
    with a schema) becomes a list of {key, value}; `from_api` turns it back."""
    s = {k: v for k, v in s.items() if k not in _UNSUPPORTED}
    if s.get("type") == "object":
        extra = s.get("additionalProperties")
        if isinstance(extra, dict) and not s.get("properties"):
            return {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                               "properties": {"key": {"type": "string"}, "value": api_schema(extra)},
                                               "required": ["key", "value"]}}
        props = {k: api_schema(v) for k, v in (s.get("properties") or {}).items()}
        return {**s, "properties": props, "required": list(props), "additionalProperties": False}
    if s.get("type") == "array" and isinstance(s.get("items"), dict):
        return {**s, "items": api_schema(s["items"])}
    return s


def from_api(value, s: dict):
    """Undoes `api_schema`'s map-to-list change so the answer has the kit's shape."""
    if s.get("type") == "object":
        extra = s.get("additionalProperties")
        if isinstance(extra, dict) and not s.get("properties") and isinstance(value, list):
            return {str(i.get("key")): from_api(i.get("value"), extra) for i in value if isinstance(i, dict)}
        if isinstance(value, dict):
            props = s.get("properties") or {}
            return {k: from_api(v, props[k]) if k in props else v for k, v in value.items()}
    if s.get("type") == "array" and isinstance(value, list) and isinstance(s.get("items"), dict):
        return [from_api(v, s["items"]) for v in value]
    return value


_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def fit_lengths(value, s: dict):
    """A copy of `value` with every string longer than its schema's maxLength shortened at a word boundary."""
    if isinstance(value, str) and "maxLength" in s and len(value) > s["maxLength"]:
        cut = value[: s["maxLength"]].rstrip()
        head = cut.rsplit(" ", 1)[0] if " " in cut else cut
        return head.rstrip(" ,;:-–—")
    if isinstance(value, list) and isinstance(s.get("items"), dict):
        return [fit_lengths(v, s["items"]) for v in value]
    if isinstance(value, dict):
        props = s.get("properties") or {}
        return {k: fit_lengths(v, props[k]) if k in props else v for k, v in value.items()}
    return value


def validate(value, s: dict, path: str = "$") -> list[str]:
    """The kit schema's rules this file relies on (draft-07 subset): type, required, properties,
    additionalProperties, items, enum, min/maxItems, min/maxLength, pattern, minimum/maximum. Returns problems."""
    out: list[str] = []
    t = s.get("type")
    types = t if isinstance(t, list) else [t] if t else []
    if types:
        ok = any((isinstance(value, (int, float)) and not isinstance(value, bool)) if x == "number" else
                 (isinstance(value, int) and not isinstance(value, bool)) if x == "integer" else
                 isinstance(value, _TYPES.get(x, object)) for x in types)
        if not ok:
            return [f"{path}: expected {'/'.join(types)}"]
    if "enum" in s and value not in s["enum"]:
        out.append(f"{path}: not one of {s['enum']}")
    if isinstance(value, str):
        if "minLength" in s and len(value) < s["minLength"]:
            out.append(f"{path}: shorter than {s['minLength']}")
        if "maxLength" in s and len(value) > s["maxLength"]:
            out.append(f"{path}: longer than {s['maxLength']}")
        if "pattern" in s and not re.search(s["pattern"], value):
            out.append(f"{path}: does not match {s['pattern']}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in s and value < s["minimum"]:
            out.append(f"{path}: below {s['minimum']}")
        if "maximum" in s and value > s["maximum"]:
            out.append(f"{path}: above {s['maximum']}")
    if isinstance(value, list):
        if "minItems" in s and len(value) < s["minItems"]:
            out.append(f"{path}: fewer than {s['minItems']} items")
        if "maxItems" in s and len(value) > s["maxItems"]:
            out.append(f"{path}: more than {s['maxItems']} items")
        if isinstance(s.get("items"), dict):
            for i, v in enumerate(value):
                out += validate(v, s["items"], f"{path}[{i}]")
    if isinstance(value, dict):
        for k in s.get("required", []):
            if k not in value:
                out.append(f"{path}.{k}: missing")
        props = s.get("properties") or {}
        for k, v in value.items():
            if k in props:
                out += validate(v, props[k], f"{path}.{k}")
            elif isinstance(s.get("additionalProperties"), dict):
                out += validate(v, s["additionalProperties"], f"{path}.{k}")
    return out


# --- the engine ------------------------------------------------------------------------------------------------
@dataclass
class Generation:
    output: dict
    score: dict | None = None
    guard: dict = field(default_factory=dict)
    attempts: int = 1
    skill_version: str = ""
    rules_version: str = ""


def clean_input(text: str | None) -> str | None:
    """Counsellor-typed text before it reaches the model: refused if the cleaner finds anything."""
    if not text:
        return text
    found = deid.find_identifiers(text)
    if found:
        counts: dict[str, int] = {}
        for f in found:
            counts[f.type] = counts.get(f.type, 0) + 1
        raise IdentifiersInInput(counts)
    return " ".join(text.split())


def brand_summary(brand: dict) -> str:
    keys = ("display_name", "qualification", "registration_no", "city", "languages", "specialties", "tone", "offer",
            "must_say", "never_say")
    return "Brand Kit (typed by the counsellor; use only these facts about them):\n" + json.dumps(
        {k: brand[k] for k in keys if brand.get(k)}, ensure_ascii=False)


def score_passes(score: dict) -> bool:
    """Our own check of the grader's numbers (its "average" and "pass" are not trusted)."""
    values = list((score.get("scores") or {}).values())
    return bool(values) and _average(score) >= PASS_AVERAGE and min(values) >= PASS_MIN


def _average(score: dict | None) -> float:
    if not score:
        return -1.0
    values = list((score.get("scores") or {}).values())
    return round(sum(values) / len(values), 2) if values else float(score.get("average", 0))


class GrowthAI:
    """`model` is anything with run_structured(system, user, schema, max_tokens) → (dict | None, usage): the
    ModelRouter in the server, a fake in tests. `log(entry)` receives one dict per model call.

    `own_model(cid)` (BYOK Scale, owner 26 Dec 2026): the counsellor's own Gemini model, or None to use ours; it may
    raise GrowthOwnKeyError (key missing or known bad). A failing own model is never retried with ours:
    `own_error(cid, exc)` turns the failure into the GrowthOwnKeyError to raise."""

    def __init__(self, model, log: Callable[[dict], None] | None = None, clock=time.monotonic,
                 own_model: Callable[[object], object] | None = None,
                 own_error: Callable[[object, Exception], GrowthOwnKeyError] | None = None):
        self.model, self.log, self.clock = model, log or (lambda e: None), clock
        self.own_model, self.own_error = own_model, own_error

    def _system(self, sk: Skill, brand: dict) -> list[str]:
        # Stable parts first (prompt caching), the counsellor's Brand Kit last.
        return [sk.text, "# Ethics Guard (these rules always apply)\n\n" + guard.rules_text(), brand_summary(brand)]

    def _call(self, sk: Skill, system: list[str], user: dict, api: dict, cid, max_tokens: int):
        started = self.clock()
        own = self.own_model(cid) if (self.own_model and cid is not None) else None
        model = own if own is not None else self.model
        model_id = ("own:" if own is not None else "") + str(getattr(model, "model", "unknown"))
        sys_arg = system if type(getattr(model, "current", lambda: model)()).__name__ == "AnthropicClient" \
            else "\n\n".join(system)
        try:
            raw, usage = model.run_structured(sys_arg, json.dumps(user, ensure_ascii=False), api,
                                              max_tokens=max_tokens)
        except Exception as e:  # noqa: BLE001 - provider errors become one clear message
            if own is not None:
                self.log({"clinician_id": cid, "skill": sk.name, "skill_version": sk.version, "model": model_id,
                          "ok": False, "input_tokens": 0, "output_tokens": 0, "error": type(e).__name__,
                          "latency_ms": int((self.clock() - started) * 1000)})
                raise (self.own_error(cid, e) if self.own_error else
                       GrowthOwnKeyError("provider_error", "Your own AI key could not be used. Try again.")) from None
            raw, usage = None, {}
            # The provider's own error (status and reason), for the server log only: never the inputs or output.
            LOG.warning("growth AI call failed: skill=%s model=%s %s: %s", sk.name, model_id, type(e).__name__,
                        str(e)[:300])
            self.log({"clinician_id": cid, "skill": sk.name, "skill_version": sk.version, "model": model_id,
                      "ok": False, "input_tokens": 0, "output_tokens": 0, "error": type(e).__name__,
                      "latency_ms": int((self.clock() - started) * 1000)})
            raise GrowthAIError("The writing service didn't answer. Please try again in a minute.")
        self.log({"clinician_id": cid, "skill": sk.name, "skill_version": sk.version, "model": model_id,
                  "ok": raw is not None, "input_tokens": int(usage.get("input_tokens", 0)),
                  "output_tokens": int(usage.get("output_tokens", 0)),
                  "latency_ms": int((self.clock() - started) * 1000)})
        return raw

    def generate(self, skill_name: str, inputs: dict, schema_name: str, *, brand: dict, cid=None,
                 max_tokens: int = GENERATE_MAX_TOKENS) -> dict:
        """One answer matching the kit schema. An unusable answer (no JSON, or the schema's rules broken) is
        repaired up to twice with the problems listed (models overshoot tight length limits); then GrowthAIError.
        The rules broken go to the server log: field paths and limits only, never content."""
        sk, s = skill(skill_name), schema(schema_name)
        api, system = api_schema(s), self._system(sk, brand)
        payload = dict(inputs)
        problems: list[str] = []
        for attempt in range(1 + REPAIRS):
            raw = self._call(sk, system, payload, api, cid, max_tokens)
            out = from_api(raw, s) if raw is not None else None
            problems = ["the answer was empty or not valid JSON"] if out is None else validate(out, s)
            if not problems:
                return out
            payload = {**inputs, "previous_output": out, "fix_instructions": [
                "Return JSON that matches the schema exactly. Fix: " + "; ".join(problems[:8]) +
                ". Where a text is too long, rewrite it shorter than the limit; don't cut words off."]}
        LOG.warning("growth AI answer unusable: skill=%s schema=%s problems=%s", skill_name, schema_name,
                    "; ".join(problems[:8])[:600])
        if out is not None and all(" longer than " in p for p in problems):
            fitted = fit_lengths(out, s)            # only too long: shorten at a word boundary rather than fail
            if not validate(fitted, s):
                return fitted
        raise GrowthAIError("The draft couldn't be prepared this time. Please try again.")

    def produce(self, skill_name: str, grader_name: str, inputs: dict, schema_name: str, *, kind: str,
                guard_fields: Callable[[dict], dict], brand: dict, sensitive: bool = False,
                hook_family: str | None = None, language: str = "en", cid=None,
                extra_check: Callable[[dict], list[str]] | None = None) -> Generation:
        """Generate, guard, grade and improve. A guard block is sent back as fix instructions (it counts as a
        retry), and so is any problem `extra_check` finds (e.g. a keyword already used). Returns the best version
        that passed both, with its score; raises GrowthAIError if none did."""
        sk = skill(skill_name)
        best: Generation | None = None
        fix: list[str] = []
        previous = None
        for attempt in range(1 + MAX_RETRIES):
            payload = {**inputs, **({"previous_output": previous, "fix_instructions": fix} if fix else {})}
            out = self.generate(skill_name, payload, schema_name, brand=brand, cid=cid)
            checked = guard.check(kind, guard_fields(out), sensitive=sensitive, hook_family=hook_family,
                                  language=language, brand=brand)
            previous = out
            extra = extra_check(out) if extra_check else []
            if checked.block or extra:
                fix = ([f"{f.message} {f.fix}" for f in checked.blocks] + extra)[:5]
                continue
            try:
                score = self.generate(grader_name, {"output": out, "inputs": inputs}, "score", brand=brand, cid=cid,
                                      max_tokens=GRADER_MAX_TOKENS)
            except GrowthAIError:
                # The quality check couldn't run (provider refused or failed). The draft already passed the Ethics
                # Guard and the counsellor reviews it before approving: keep the best graded version so far, or this
                # one without a score, rather than lose a finished draft.
                if best is None:
                    best = Generation(out, None, checked.to_json(), attempt + 1, sk.version, guard.rules()["version"])
                break
            gen = Generation(out, score, checked.to_json(), attempt + 1, sk.version, guard.rules()["version"])
            if best is None or _average(score) > _average(best.score):
                best = gen
            if score_passes(score):
                break
            fix = [str(x) for x in (score.get("fix_instructions") or [])][:5] or ["Raise the weakest scores."]
        if best is None:
            raise GrowthAIError("Every draft broke a content rule. Try a different hook or topic.")
        best.attempts = attempt + 1
        return best


def crisis_inputs(language: str, sensitive: bool, country: str | None = None) -> dict:
    """What generators receive about the crisis line (only from the register; the counsellor's country)."""
    return {"crisis_line": crisis.short_line(language, country)} if sensitive else {}
