"""Demo videos (owner, 28 Dec 2026): how YourCounselor works, shown in Account and once after the Brand Kit.

The admin pastes a link for each video in the web admin (an unlisted YouTube link or any https link); nothing is
uploaded here. Counsellors in India get English and Hindi; counsellors outside India get the international video.
A video with no link is not shown, so the app shows nothing until the admin adds one.
"""
from __future__ import annotations

from urllib.parse import urlparse

# key -> (who sees it, button label)
VIDEOS = {
    "india_en": ("india", "English"),
    "india_hi": ("india", "Hindi"),
    "intl": ("abroad", "English"),
}
MAX_URL = 500


class VideoError(ValueError):
    pass


def clean(body: dict) -> dict:
    """{key: {"url": https link, "minutes": 1-60 or None}}. An empty link removes that video."""
    out = {}
    for key, value in (body or {}).items():
        if key not in VIDEOS:
            raise VideoError(f"Unknown video: {key}.")
        value = value or {}
        url = str(value.get("url") or "").strip()
        if not url:
            continue
        p = urlparse(url)
        if len(url) > MAX_URL or p.scheme != "https" or not p.netloc or any(ch.isspace() for ch in url):
            raise VideoError(f"{VIDEOS[key][1]} ({key}): give a full https:// link.")
        minutes = value.get("minutes")
        if minutes in ("", None):
            minutes = None
        else:
            try:
                minutes = int(minutes)
            except (TypeError, ValueError):
                raise VideoError(f"{key}: minutes must be a whole number.") from None
            if not 1 <= minutes <= 60:
                raise VideoError(f"{key}: minutes from 1 to 60.")
        out[key] = {"url": url, "minutes": minutes}
    return out


def for_country(videos: dict | None, country: str | None) -> list[dict]:
    """The videos this counsellor sees, in a fixed order. Unknown or missing country counts as India."""
    who = "india" if (country or "IN").upper() == "IN" else "abroad"
    out = []
    for key, (group, label) in VIDEOS.items():
        v = (videos or {}).get(key)
        if group == who and v and v.get("url"):
            out.append({"key": key, "label": label, "url": v["url"], "minutes": v.get("minutes")})
    return out
