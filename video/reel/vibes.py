"""Vibes: the whole look of a reel in one choice (colours, fonts, caption style, layout, pace, music, sound).

Two layouts:
- "stage": the speaker in a rounded box at the top, a styled stage below with the topic title and the captions,
  and full-screen icon scenes on the key ideas (vertical shapes only; other shapes use "full").
- "full": the speaker fills the frame; icon scenes and graphics cut in on the key ideas.

Every vibe has a dark (near-black) background with light text (owner's choice, 23 December 2026: white
backgrounds did not look good in reels). Backgrounds are drawn here with numpy/OpenCV (gradients, soft glows, patterns): no stock images, no licence."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path



@dataclass(frozen=True)
class Vibe:
    key: str
    label: str
    layout: str                   # stage | full
    bg: tuple[str, str]           # gradient top → bottom (RRGGBB)
    primary: str                  # cards, panels
    accent: str                   # highlights, numbers
    text: str                     # text on the background
    font: str                     # titles
    body_font: str
    caption: str                  # default caption style (captions.STYLES)
    components: tuple[str, ...]   # graphics this vibe may use
    scenes_per_minute: float      # icon scenes at "dynamic" intensity
    music: str | None             # finishing.MUSIC_MOODS
    sfx: bool = True
    punch: bool = True            # jump-cut zooms
    pattern: str = ""             # dots | grid | lines | paper | ""
    grade: str = ""               # extra colour grade (FFmpeg eq)


ALL = ("title", "keyword", "steps", "definition", "question", "counter", "progress", "comparison", "callout",
       "quote")
VIBES: dict[str, Vibe] = {v.key: v for v in [
    Vibe("clean_explainer", "Clean Explainer", "stage", ("111318", "05060A"), "1E4E9C", "4DA3FF", "FFFFFF",
         "Poppins", "Inter", "clean", ALL, 6, "focus", pattern="dots"),
    Vibe("hype_punch", "Hype Punch", "full", ("141414", "262626"), "141414", "FFD60A", "FFFFFF",
         "Poppins", "Inter", "bold", ALL, 9, "uplifting"),
    Vibe("calm_story", "Calm Story", "stage", ("111713", "070A08"), "3F5E4A", "E0A372", "F2F5F0",
         "Fraunces", "Inter", "calm", ("title", "quote", "steps", "question", "keyword"), 4, "calm", sfx=False,
         punch=False, pattern="paper"),
    Vibe("noor", "Noor", "stage", ("0F3D3E", "082628"), "0B2E30", "E9C46A", "F7F1E3",
         "Fraunces", "Inter", "calm", ("title", "quote", "steps", "question", "keyword", "definition"), 5, "calm",
         sfx=False, punch=False, pattern="lines"),
    Vibe("news_desk", "News Desk", "stage", ("0B1F3A", "13294B"), "0B1F3A", "E63946", "FFFFFF",
         "Poppins", "Inter", "subtitle", ALL, 6, "focus", pattern="grid"),
    Vibe("desi_masti", "Desi Masti", "full", ("FF4D8D", "FFB703"), "7A1E48", "FFE66D", "FFFFFF",
         "Poppins", "Nunito", "one_word", ALL, 9, "uplifting", pattern="dots"),
    Vibe("midnight_premium", "Midnight Premium", "stage", ("120E1F", "05040A"), "1C1530", "D4AF37", "F5F0E6",
         "Fraunces", "Inter", "clean", ("title", "quote", "keyword", "steps", "definition", "question"), 5, "calm",
         punch=False, pattern="lines"),
    Vibe("explainer_doc", "Explainer Doc", "stage", ("0C1018", "05070C"), "0B3D91", "00C2C2", "FFFFFF",
         "Poppins", "Inter", "subtitle", ALL, 6, "focus", pattern="grid"),
    Vibe("dark_cinematic", "Dark Cinematic", "full", ("0A0A0A", "000000"), "111111", "FF7A00", "F2F2F2",
         "Fraunces", "Inter", "subtitle", ("title", "quote", "keyword", "question", "counter", "progress"), 5,
         "focus", punch=False, grade="eq=contrast=1.08:saturation=0.85:brightness=-0.03"),
    Vibe("sketch_flow", "Sketch Flow", "stage", ("161616", "0A0A0A"), "3A3A3A", "FF5A5F", "F5F5F5",
         "Kalam", "Kalam", "calm", ("title", "keyword", "steps", "question", "comparison", "callout"), 7, "focus",
         pattern="paper"),
    Vibe("layer_cut", "Layer Cut", "stage", ("5B2EFF", "00C2FF"), "2A0F8F", "FFFFFF", "FFFFFF",
         "Poppins", "Inter", "bold", ALL, 8, "uplifting", pattern="dots"),
]}
DEFAULT = "clean_explainer"
# The first six styles of AI Reel Studio, kept so older requests still work.
ALIASES = {"clean_expert": "clean_explainer", "calm_counsellor": "calm_story", "dynamic_viral": "hype_punch",
           "motion_graphics": "layer_cut", "minimal_luxury": "midnight_premium", "documentary": "explainer_doc"}
INTENSITY_SCALE = {"natural": 0.5, "dynamic": 1.0, "viral": 1.5}


def get(key: str | None) -> Vibe:
    key = ALIASES.get(key or "", key or "")
    return VIBES.get(key, VIBES[DEFAULT])


def rgb(hex6: str) -> tuple[int, int, int]:
    h = hex6.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _bgr(hex6: str) -> tuple[int, int, int]:
    r, g, b = rgb(hex6)
    return b, g, r


def luminance(hex6: str) -> float:
    r, g, b = rgb(hex6)
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255


def _gradient(w: int, h: int, top: str, bottom: str):
    import numpy as np
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    a, b = np.array(_bgr(top), np.float32), np.array(_bgr(bottom), np.float32)
    return np.repeat((a * (1 - t) + b * t), w, axis=1)


def _pattern(img, v: Vibe) -> None:
    import cv2
    import numpy as np
    h, w = img.shape[:2]
    k = min(w, h) / 1080
    ink = np.array(_bgr(v.text), np.float32)
    layer = np.zeros((h, w), np.float32)
    if v.pattern == "dots":
        step = int(46 * k)
        for y in range(step // 2, h, step):
            for x in range(step // 2, w, step):
                cv2.circle(layer, (x, y), max(1, int(3 * k)), 1.0, -1, cv2.LINE_AA)
        alpha = 0.06
    elif v.pattern == "grid":
        step = int(72 * k)
        for x in range(0, w, step):
            cv2.line(layer, (x, 0), (x, h), 1.0, max(1, int(2 * k)), cv2.LINE_AA)
        for y in range(0, h, step):
            cv2.line(layer, (0, y), (w, y), 1.0, max(1, int(2 * k)), cv2.LINE_AA)
        alpha = 0.05
    elif v.pattern == "lines":
        step = int(90 * k)
        for x in range(-h, w, step):
            cv2.line(layer, (x, h), (x + h, 0), 1.0, max(1, int(2 * k)), cv2.LINE_AA)
        alpha = 0.05
    elif v.pattern == "paper":
        rng = np.random.default_rng(7)
        layer = cv2.GaussianBlur(rng.random((h, w), dtype=np.float32), (0, 0), 1.2)
        alpha = 0.05
    else:
        return
    img[:] = img * (1 - alpha * layer[..., None]) + ink * (alpha * layer[..., None])


def background(v: Vibe, w: int, h: int, dest: Path, glow: tuple[float, float, float] | None = None,
               box: tuple[int, int, int, int, int] | None = None) -> Path:
    """The vibe's background as a PNG of w×h. `glow` (cx, cy, radius as shares of w/h/short side) adds a soft
    accent-coloured disc behind a scene's icon. `box` (x, y, w, h, radius) adds the speaker box's shadow and
    accent frame."""
    import cv2
    import numpy as np
    img = _gradient(w, h, *v.bg)
    _pattern(img, v)
    if box:
        x, y, bw, bh, r = box
        k = w / 1080
        sh = np.zeros((h, w), np.float32)
        cv2.rectangle(sh, (x, y + int(18 * k)), (x + bw, y + bh + int(18 * k)), 1.0, -1)
        sh = cv2.GaussianBlur(sh, (0, 0), 26 * k)
        img = img * (1 - 0.35 * sh[..., None])
        frame = np.zeros((h, w), np.uint8)
        pad = int(10 * k)
        rounded = rounded_mask(bw + 2 * pad, bh + 2 * pad, r + pad, None)
        frame[y - pad:y + bh + pad, x - pad:x + bw + pad] = rounded
        f = frame.astype(np.float32)[..., None] / 255
        img = img * (1 - f) + np.array(_bgr(v.accent), np.float32) * f
    if glow:
        cx, cy, r = glow
        mask = np.zeros((h, w), np.float32)
        cv2.circle(mask, (int(cx * w), int(cy * h)), int(r * min(w, h)), 1.0, -1, cv2.LINE_AA)
        mask = cv2.GaussianBlur(mask, (0, 0), r * min(w, h) * 0.18)
        accent = np.array(_bgr(v.accent), np.float32)
        img = img * (1 - 0.22 * mask[..., None]) + accent * (0.22 * mask[..., None])
        ring = np.zeros((h, w), np.float32)
        cv2.circle(ring, (int(cx * w), int(cy * h)), int(r * min(w, h) * 1.12), 1.0, max(2, int(6 * w / 1080)),
                   cv2.LINE_AA)
        img = img * (1 - 0.5 * ring[..., None]) + accent * (0.5 * ring[..., None])
    cv2.imwrite(str(dest), np.clip(img, 0, 255).astype(np.uint8))
    return dest


def rounded_mask(w: int, h: int, radius: int, dest: Path | None):
    """White rounded rectangle on black (an alpha mask for the speaker box); the array itself if no `dest`."""
    import cv2
    import numpy as np
    m = np.zeros((h, w), np.uint8)
    r = max(1, min(radius, w // 2, h // 2))
    cv2.rectangle(m, (r, 0), (w - r, h), 255, -1)
    cv2.rectangle(m, (0, r), (w, h - r), 255, -1)
    for cx, cy in ((r, r), (w - r - 1, r), (r, h - r - 1), (w - r - 1, h - r - 1)):
        cv2.circle(m, (cx, cy), r, 255, -1, cv2.LINE_AA)
    if dest is None:
        return m
    cv2.imwrite(str(dest), m)
    return dest


@dataclass(frozen=True)
class Stage:
    """Stage layout geometry in output pixels."""
    box_x: int
    box_y: int
    box_w: int
    box_h: int
    radius: int
    title_y: int                  # centre of the topic title
    graphic_y: int                # centre of the free area for graphics
    caption_margin: int           # captions' bottom margin


def stage_geometry(w: int, h: int) -> Stage:
    """Speaker box at the top; title under it; captions above the platform's buttons (bottom ~23%)."""
    k = w / 1080
    box_w = int(960 * k) // 2 * 2
    box_h = int(min(h * 0.50, box_w * 1.0)) // 2 * 2
    box_y = int(h * 0.065) // 2 * 2
    title_y = box_y + box_h + int(80 * k)
    caption_margin = int(h * 0.235)
    graphic_y = box_y + int(box_h * 0.76)          # graphics sit on a card over the lower part of the box
    return Stage((w - box_w) // 2 // 2 * 2, box_y, box_w, box_h, int(44 * k), title_y, graphic_y, caption_margin)
