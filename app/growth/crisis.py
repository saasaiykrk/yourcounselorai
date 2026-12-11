"""
Crisis numbers for Growth Studio content, read from the one approved register,
skill/clinical-assist/references/crisis-resources.md (CLAUDE.md rule 8). Nothing here holds a number: the
register is parsed, and the wording around the numbers comes from skill/growth-studio/rules/ethics-guard.md
section 9. A change to the register reaches every crisis line, disclaimer and footer at the next start.
"""
from __future__ import annotations

import pathlib
import re
from functools import lru_cache

ROOT = pathlib.Path(__file__).resolve().parents[2]
REGISTER = ROOT / "skill" / "clinical-assist" / "references" / "crisis-resources.md"
GUARD_RULES = ROOT / "skill" / "growth-studio" / "rules" / "ethics-guard.md"

# Which register row is which (matched on the service name; the numbers are taken from the row).
_SERVICES = {"telemanas": "Tele-MANAS", "emergency": "Emergency Response Support System", "child": "Child Helpline",
             "women": "Women Helpline"}


class RegisterError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def numbers() -> dict[str, list[str]]:
    """{"telemanas": ["14416", "1-800-891-4416"], "emergency": ["112"], ...} from the register's table. Rows struck
    through (~~…~~) are not listed. Raises RegisterError if a needed service is missing."""
    rows: dict[str, list[str]] = {}
    for line in REGISTER.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2 or cells[0].startswith("~~"):
            continue
        nums = re.findall(r"\*\*([0-9][0-9-]*)\*\*", cells[1])
        for key, name in _SERVICES.items():
            if name.lower() in cells[0].lower() and nums:
                rows[key] = nums
    missing = [k for k in ("telemanas", "emergency") if k not in rows]
    if missing:
        raise RegisterError(f"crisis register has no number for: {', '.join(missing)}")
    return rows


def all_numbers() -> set[str]:
    return {n for ns in numbers().values() for n in ns}


@lru_cache(maxsize=3)
def short_line(language: str = "en") -> str:
    """"In crisis? Call Tele-MANAS 14416 (free, 24x7) or 112." in en, hi or hinglish."""
    labels = {"en": "English", "hi": "Hindi", "hinglish": "Hinglish"}
    label = labels.get(language, "English")
    m = re.search(rf'^- {label}: "(.+)"\s*$', GUARD_RULES.read_text(encoding="utf-8"), re.M)
    if not m:
        raise RegisterError(f"ethics-guard.md section 9 has no {label} crisis line")
    n = numbers()
    return m.group(1).format(telemanas=n["telemanas"][0], emergency=n["emergency"][0])


def disclaimer(display_name: str, language: str = "en") -> str:
    """The mandatory handout disclaimer (ethics-guard.md section 6), with the counsellor's name and crisis line."""
    text = GUARD_RULES.read_text(encoding="utf-8")
    m = re.search(r"^> \*\*Disclaimer:\*\* (.+)$", text, re.M)
    if not m:
        raise RegisterError("ethics-guard.md section 6 has no disclaimer")
    return m.group(1).replace("{display_name}", display_name).replace("{crisis_line}", short_line(language))


def footer(language: str = "en") -> str:
    """Lead page and Google footer (ethics-guard.md section 7)."""
    return f"Not for emergencies. {short_line(language)}"


_NUMBER_RUN = re.compile(r"(?<![\d-])(?:\d[\d-]{1,14}\d|\d{3,})(?![\d-])")


def unknown_numbers(text: str, allowed: set[str] = frozenset()) -> list[str]:
    """Phone-like numbers in `text` (3+ digits) that are neither in the register nor in `allowed` (e.g. the
    counsellor's own WhatsApp). Used to stop a crisis number that is not in the register."""
    known = all_numbers() | set(allowed)
    return [m for m in _NUMBER_RUN.findall(text) if m not in known and len(m.replace("-", "")) >= 3]
