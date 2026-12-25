"""
Crisis numbers for Growth Studio content, read from the one approved register,
skill/clinical-assist/references/crisis-resources.md (CLAUDE.md rule 8). Nothing here holds a number: the
register is parsed, and the wording around the numbers comes from app/growth/rules/ethics-guard.md
section 9. A change to the register reaches every crisis line, disclaimer and footer at the next start.
"""
from __future__ import annotations

import pathlib
import re
from functools import lru_cache

ROOT = pathlib.Path(__file__).resolve().parents[2]
REGISTER = ROOT / "skill" / "clinical-assist" / "references" / "crisis-resources.md"
# Other countries (owner's decision, 25 December 2026; CLAUDE.md, Growth Studio): Growth content only.
OTHER_COUNTRIES = ROOT / "app" / "growth" / "rules" / "crisis-other-countries.md"
GUARD_RULES = pathlib.Path(__file__).resolve().parent / "rules" / "ethics-guard.md"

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


# Countries a counsellor can choose (owner, 25 December 2026). Their numbers come only from OTHER_COUNTRIES (owner-
# approved); a country not listed there shows India's lines.
COUNTRIES = {"IN": "India", "GB": "United Kingdom", "US": "United States", "CA": "Canada", "AU": "Australia",
             "SG": "Singapore", "DE": "Germany", "FR": "France", "AE": "United Arab Emirates", "SA": "Saudi Arabia",
             "QA": "Qatar", "BH": "Bahrain", "KW": "Kuwait", "OM": "Oman"}


@lru_cache(maxsize=1)
def other_countries() -> dict[str, dict]:
    """{"GB": {"emergency": ["999"], "service": "Samaritans", "line": ["116 123"]}, ...} from the "Other countries"
    table of OTHER_COUNTRIES. A row without a crisis number has line == [] (emergency number only)."""
    if not OTHER_COUNTRIES.exists():
        return {}
    text = OTHER_COUNTRIES.read_text(encoding="utf-8")
    if "## Other countries" not in text:
        return {}
    section = text.split("## Other countries", 1)[1].split("\n## ", 1)[0]
    out: dict[str, dict] = {}
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 5 or cells[1] not in COUNTRIES or cells[1] == "IN":
            continue
        emergency = re.findall(r"\*\*([0-9][0-9 -]*[0-9]|[0-9])\*\*", cells[2])
        numbers_ = re.findall(r"\*\*([0-9][0-9 -]*[0-9]|[0-9])\*\*", cells[4])
        if emergency:
            out[cells[1]] = {"emergency": emergency, "service": cells[3] if numbers_ else "", "line": numbers_}
    return out


def country_code(country: str | None) -> str:
    """The counsellor's country when the register has its lines, else India."""
    return country if country in other_countries() else "IN"


def main_number(country: str | None = None) -> str:
    """The number every sensitive piece must carry: Tele-MANAS in India, the country's crisis line elsewhere (its
    emergency number when the register lists no crisis line)."""
    code = country_code(country)
    if code == "IN":
        return numbers()["telemanas"][0]
    row = other_countries()[code]
    return (row["line"] or row["emergency"])[0]


def all_numbers() -> set[str]:
    """Every number in the register, India and other countries (no other number may appear near crisis words)."""
    india = {n for ns in numbers().values() for n in ns}
    abroad = {n for row in other_countries().values() for n in (*row["emergency"], *row["line"])}
    return india | abroad


@lru_cache(maxsize=64)
def short_line(language: str = "en", country: str | None = None) -> str:
    """"In crisis? Call Tele-MANAS 14416 (free, 24x7) or 112." in en, hi or hinglish; for another country in the
    register, its own line ("In crisis? Call Samaritans 116 123 or 999."), in English until translations are
    approved."""
    code = country_code(country)
    if code != "IN":
        row = other_countries()[code]
        key = "Other country" if row["line"] else "Other country, emergency only"
        m = re.search(rf'^- {key}: "(.+)"\s*$', GUARD_RULES.read_text(encoding="utf-8"), re.M)
        if not m:
            raise RegisterError(f"ethics-guard.md section 9 has no '{key}' crisis line")
        return m.group(1).format(service=row["service"], line=" or ".join(row["line"][:1]),
                                 emergency=row["emergency"][0])
    labels = {"en": "English", "hi": "Hindi", "hinglish": "Hinglish"}
    label = labels.get(language, "English")
    m = re.search(rf'^- {label}: "(.+)"\s*$', GUARD_RULES.read_text(encoding="utf-8"), re.M)
    if not m:
        raise RegisterError(f"ethics-guard.md section 9 has no {label} crisis line")
    n = numbers()
    return m.group(1).format(telemanas=n["telemanas"][0], emergency=n["emergency"][0])


def disclaimer(display_name: str, language: str = "en", country: str | None = None) -> str:
    """The mandatory handout disclaimer (ethics-guard.md section 6), with the counsellor's name and crisis line."""
    text = GUARD_RULES.read_text(encoding="utf-8")
    m = re.search(r"^> \*\*Disclaimer:\*\* (.+)$", text, re.M)
    if not m:
        raise RegisterError("ethics-guard.md section 6 has no disclaimer")
    return m.group(1).replace("{display_name}", display_name).replace("{crisis_line}", short_line(language, country))


def footer(language: str = "en", country: str | None = None) -> str:
    """Lead page and Google footer (ethics-guard.md section 7)."""
    return f"Not for emergencies. {short_line(language, country)}"


_NUMBER_RUN = re.compile(r"(?<![\d-])(?:\d[\d-]{1,14}\d|\d{3,})(?![\d-])")


def unknown_numbers(text: str, allowed: set[str] = frozenset()) -> list[str]:
    """Phone-like numbers in `text` (3+ digits) that are neither in the register nor in `allowed` (e.g. the
    counsellor's own WhatsApp). Used to stop a crisis number that is not in the register."""
    known = all_numbers() | set(allowed)
    for n in sorted((n for n in known if " " in n), key=len, reverse=True):   # "116 123" is one number
        text = text.replace(n, n.replace(" ", ""))
    known = known | {n.replace(" ", "") for n in known}
    return [m for m in _NUMBER_RUN.findall(text) if m not in known and len(m.replace("-", "")) >= 3]
