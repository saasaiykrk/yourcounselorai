"""
The outreach rules, as plain functions: which profile links are accepted, who counts as a psychologist, and how a
message is filled in. No network and no database here. Never logs a name or a link.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date
from urllib.parse import quote, unquote, urlencode, urlsplit, urlunsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

STEPS = 3                                   # the first message and two follow-ups; then nobody is messaged again

FIRST_MESSAGE = """Hi [Name], thank you for connecting!

I'm the founder of YourCounselor, a platform made for psychologists in India. It helps with case work, therapy \
modules and Instagram content.

May I ask what takes up most of your time right now: client work, or finding new clients?

[Your name]"""

DETAILED_MESSAGE = """Hi [Name], thank you for connecting!

I'm the founder of YourCounselor, a platform made for psychologists in India. With it you can:

🧠 Take cases with AI guidance: step-by-step support, with every clinical decision staying yours
📚 Learn from a library of therapy modules, with client handouts you can print
💡 Never run out of ideas: 1,200 ready topics for your reels
🎬 Create Instagram content: scripts, captions and reels
🗣️ Get your scripts in 16 languages, including Hindi, Hinglish, Marathi, Tamil and Bengali
🎥 Record with a teleprompter and let AI edit your video
📄 Make free PDF guides in your own branding, with the reply written, ready to send to people who DM you
🏥 Set up your own online clinic page where clients book appointments
📅 Get a Google Meet link automatically with each online booking

I'd love to show you in a short free demo. Pick a time here:
[demo link]

If now isn't a good time, no problem. Happy to stay connected!

[Your name]"""

FOLLOW_UP_1 = """Hi [Name], a quick follow-up. I'd love to show you YourCounselor in a short free demo. \
You can pick a time here: [demo link]

If it's not for you, no problem at all.

[Your name]"""

FOLLOW_UP_2 = """Hi [Name], one last note from me about the free YourCounselor demo. If you'd like to see it, \
you can book here: [demo link]

If not, no problem at all. Happy to stay connected!

[Your name]"""

DEMO_INVITE = """Thank you, [Name]! I'd be happy to show you YourCounselor in a short free demo. \
Pick a time that suits you here: [demo link]

[Your name]"""

CONNECT_NOTE = ("Hi, I'm the founder of YourCounselor, a platform made for psychologists in India. "
                "I'd be glad to connect with you.")

TITLE_WORDS = ["psychologist", "counsellor", "counselor", "psychotherapist", "therapist"]
# Titles that contain one of the words above but usually mean another job: the admin decides.
OTHER_JOB = re.compile(r"physio|\b(occupational|speech|massage|respiratory|radiation|beauty|skin|spa)\b"
                       r"|\b(career|admissions?|education|overseas|visa|travel|abroad|academic|sales|loan|course)\s+counsell?or",
                       re.I)
RELATED = re.compile(r"psych|counsel|therap|mental|wellness|well-?being|coach|heal(er|ing)|mindful|hypno|rehab"
                     r"|de-?addiction|special educator|social worker", re.I)
SLUG = re.compile(r"[^\s/?#<>\"'\\]{1,200}")


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    my_name: str = Field(default="", max_length=80)
    demo_link: str = Field(default="https://yourcounselor.in/freedemo", max_length=300)
    connect_note: str = Field(default=CONNECT_NOTE, max_length=300)
    first_message: str = Field(default=FIRST_MESSAGE, min_length=1, max_length=4000)
    follow_up_1: str = Field(default=FOLLOW_UP_1, min_length=1, max_length=4000)
    follow_up_2: str = Field(default=FOLLOW_UP_2, min_length=1, max_length=4000)
    demo_invite: str = Field(default=DEMO_INVITE, min_length=1, max_length=4000)
    title_words: list[str] = Field(default_factory=lambda: list(TITLE_WORDS), min_length=1, max_length=40)
    window_days: int = Field(default=30, ge=1, le=3650)
    follow_up_1_days: int = Field(default=10, ge=1, le=90)
    follow_up_2_days: int = Field(default=15, ge=1, le=90)       # after the first follow-up
    daily_limit: int = Field(default=15, ge=1, le=50)

    @field_validator("demo_link")
    @classmethod
    def _https(cls, v: str) -> str:
        if v and (urlsplit(v).scheme != "https" or not urlsplit(v).hostname):
            raise ValueError("The demo link must start with https://")
        return v

    @field_validator("title_words")
    @classmethod
    def _words(cls, v: list[str]) -> list[str]:
        words = list(dict.fromkeys(w.strip().lower()[:60] for w in v if w.strip()))
        if not words:
            raise ValueError("Keep at least one job-title word.")
        return words

    @property
    def ready(self) -> bool:
        return bool(self.my_name and self.demo_link)


def profile_url(raw: str) -> str | None:
    """One form for each LinkedIn profile link, or None if it isn't one. https only."""
    try:
        u = urlsplit((raw or "").strip())
        host = (u.hostname or "").lower()
        odd = u.username is not None or u.port not in (None, 443)
    except ValueError:
        return None
    if u.scheme.lower() != "https" or odd or not (host == "linkedin.com" or host.endswith(".linkedin.com")):
        return None
    parts = [p for p in u.path.split("/") if p]
    if len(parts) < 2 or parts[0].lower() != "in":
        return None
    slug = unquote(parts[1]).strip().lower()
    if not SLUG.fullmatch(slug):
        return None
    return "https://www.linkedin.com/in/" + quote(slug, safe="-_.~")


def clean(text: str, limit: int) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", " ", text or "")).strip()[:limit]


def _has_word(text: str, words: list[str]) -> bool:
    return any(re.search(rf"\b{re.escape(w)}s?\b", text, re.I) for w in words)


def classify(name: str, title: str, words: list[str], has_titles: bool) -> str:
    """psych (clear match) | unknown (the file has no job titles) | check (the admin decides) | other (not stored)."""
    if _has_word(title, words):
        return "check" if OTHER_JOB.search(title) else "psych"
    if _has_word(name, words):
        return "check" if OTHER_JOB.search(name) else "psych"
    if not title:
        return "check" if has_titles else "unknown"
    return "check" if RELATED.search(title) else "other"


def greeting_name(first: str, full: str) -> str:
    """The name for "Hi ...": the first name without emoji, titles after a comma, or shouting capitals."""
    for raw in (first, full):
        kept = "".join(c if unicodedata.category(c)[0] in "LM" or c in " .'’-" else " "
                       for c in re.split(r"[,(|]", raw or "")[0])
        name = clean(kept, 60)
        if sum(c.isalpha() for c in name) >= 2:
            return name.title() if name.isupper() or name.islower() else name
    return "there"


def booking_link(link: str, code: str) -> str:
    """The demo link with this person's code, so the booking finds them again."""
    u = urlsplit(link)
    return urlunsplit(u._replace(query="&".join(x for x in (u.query, urlencode({"li": code})) if x)))


def fill(template: str, *, name: str, link: str, me: str) -> str:
    values = {"[name]": name, "[demo link]": link, "[your name]": me}
    return re.sub(r"\[(name|demo link|your name)\]", lambda m: values[m.group(0).lower()], template, flags=re.I)


def parse_day(raw: str) -> date | None:
    try:
        return date.fromisoformat(raw)
    except (TypeError, ValueError):
        return None
