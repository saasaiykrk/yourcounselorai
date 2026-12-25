"""Full-screen icon scenes and the stage title (the Yebook-style edit): on a key idea the picture cuts to the vibe's
background with a big icon sliding in and a short headline above it; the captions keep running at the bottom.
The icon and the background are FFmpeg overlays (render.py); the headline and title are ASS text (libass)."""
from __future__ import annotations

from pathlib import Path

from . import icons, vibes
from .captions import DEVANAGARI, _bgr, _ts, escape, visual_order

HEADLINE_Y, ICON_Y, ICON_SIZE = 0.21, 0.47, 0.40     # shares of the frame
LOW_HEADLINE_Y, LOW_ICON_Y = 0.33, 0.57              # when the captions sit at the top, the scene moves down


def _font(text: str, font: str) -> str:
    from .scriptfont import font_for
    native = font_for(text)
    if native:
        return native
    return "Poppins ExtraBold" if font == "Poppins" else font          # headlines want the heaviest weight


def scene_styles(v: vibes.Vibe, scale: float) -> list[str]:
    return [f"Style: SHead,{v.font},{round(128 * scale)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,"
            f"100,100,1,0,1,0,0,5,0,0,0,1",
            f"Style: STitle,{v.font},{round(70 * scale)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,"
            f"100,100,0,0,1,0,0,5,0,0,0,1"]


def scene_events(scenes: list[dict], w: int, h: int, v: vibes.Vibe, captions_top: bool = False) -> list[str]:
    """Headlines: pop in, accent underline growing under them."""
    k = w / 1080
    out = []
    for sc in scenes:
        s, e, text = sc["start"], sc["end"], sc["headline"].upper() if not DEVANAGARI.search(sc["headline"]) \
            else sc["headline"]
        y = int(h * (LOW_HEADLINE_Y if captions_top else HEADLINE_Y))
        out.append(f"Dialogue: 6,{_ts(s + 0.05)},{_ts(e)},SHead,,0,0,0,,{{\\an5\\pos({w // 2},{y})"
                   f"\\fn{_font(text, v.font)}\\c{_bgr(v.text)}\\q0\\fscx70\\fscy70\\t(0,180,\\fscx100\\fscy100)"
                   f"\\fad(80,120)}}{escape(visual_order(text))}")
        bar = int(220 * k)
        out.append(f"Dialogue: 6,{_ts(s + 0.2)},{_ts(e)},SHead,,0,0,0,,{{\\an7\\pos({w // 2 - bar // 2},"
                   f"{y + int(78 * k)})\\1c{_bgr(v.accent)}\\bord0\\shad0\\clip(0,0,{w // 2 - bar // 2},{h})"
                   f"\\t(0,300,\\clip(0,0,{w},{h}))\\p1}}m 0 0 l {bar} 0 {bar} {int(14 * k)} 0 {int(14 * k)}")
    return out


def title_events(topic: str, end: float, scenes: list[dict], st: vibes.Stage, w: int, v: vibes.Vibe) -> list[str]:
    """The stage title under the speaker box, shown all along except during scenes (they cover the stage)."""
    if not topic:
        return []
    gaps, t = [], 0.0
    for sc in sorted(scenes, key=lambda x: x["start"]):
        if sc["start"] > t + 0.3:
            gaps.append((t, sc["start"]))
        t = max(t, sc["end"])
    if end > t + 0.3:
        gaps.append((t, end))
    text = topic if DEVANAGARI.search(topic) else topic.upper()
    k = w / 1080
    out = []
    fs = round(min(84 * k, w * 0.82 / max(1, len(text) * 0.47)))       # long titles get smaller, never wrap
    for a, b in gaps:
        ink = "FFFFFF" if vibes.luminance(v.primary) < 0.5 else "111111"
        out.append(f"Dialogue: 5,{_ts(a)},{_ts(b)},STitle,,0,0,0,,{{\\an5\\pos({w // 2},{st.title_y})"
                   f"\\fn{_font(text, v.font)}\\c{_bgr(ink)}\\q2\\fs{fs}\\fad(150,100)}}{escape(visual_order(text))}")
        pill = int(min(w * 0.92, len(text) * fs * 0.47 + 120 * k))
        out.append(f"Dialogue: 4,{_ts(a)},{_ts(b)},STitle,,0,0,0,,{{\\an5\\pos({w // 2},{st.title_y})"
                   f"\\1c{_bgr(v.primary)}\\bord0\\shad0\\fad(150,100)\\p1}}"
                   f"m 0 0 l {pill} 0 {pill} {int(110 * k)} 0 {int(110 * k)}")
    return out


def overlays(scenes: list[dict], v: vibes.Vibe, w: int, h: int, folder: Path, captions_top: bool = False) -> list[dict]:
    """What render.py overlays for each scene: the background (with a glow behind the icon) and the icon file."""
    if not scenes:
        return []
    icon_y = LOW_ICON_Y if captions_top else ICON_Y
    bg = vibes.background(v, w, h, folder / "scene_bg.png", glow=(0.5, icon_y, ICON_SIZE * 0.62 * w / min(w, h)))
    out = []
    for sc in scenes:
        icon = icons.path(sc["icon"]) if sc.get("icon") else None
        out.append({"start": sc["start"], "end": sc["end"], "bg": bg, "icon": icon, "icon_size": ICON_SIZE,
                    "icon_y": icon_y})
    return out
