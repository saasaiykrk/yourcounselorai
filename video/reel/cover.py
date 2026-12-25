"""Covers for a finished reel: a designed cover by default, any moment of the video, or the counsellor's own picture.

- Frames come from the clean source video (no captions burned in), at moments the edit keeps.
- The best frame: a face found, eyes open (both eyes seen) and sharp (Laplacian variance on the face).
- Two sizes: Instagram 1080×1920 with the headline inside the middle 4:5 area (what the profile grid shows), and
  a YouTube thumbnail 1280×720 (picture on the right, headline on the left), JPEG well under 2 MB.
- The headline is drawn with the vibe's font and colours (libass, the same fonts as the captions).
- Optionally the cover becomes the reel's first half second, for platforms that pick their own cover frame.
Free tools only: FFmpeg and OpenCV."""
from __future__ import annotations

import math
from pathlib import Path

from .captions import _bgr, visual_order
from .graphics import contrast
from .media import run, tool
from .render import FONTS, _escape_filter_path
from .vibes import Vibe, background

IG = (1080, 1920)
YT = (1280, 720)
SAFE = (285, 1635)                 # the middle 4:5 of a 1080×1920 cover: what the Instagram grid shows
THUMB = (270, 480)
FIRST_FRAME = 0.5                  # seconds the cover shows at the start of the reel (when chosen)
MAX_HEADLINE = 60
MAX_WORDS = 9                      # total words on a cover; 4-5 read best at thumbnail size
HANDLE_SIZE = (44, 40)             # Instagram, YouTube: the smallest text on a cover
HEAVY = {"Poppins": "Poppins ExtraBold"}   # cover headlines use the heaviest cut we ship


def source_time(keeps: list[tuple[float, float]], at: float) -> float:
    """A moment of the finished reel (seconds) → the same moment in the source video."""
    t = 0.0
    for s, e in keeps:
        if at <= t + (e - s):
            return round(s + max(0.0, at - t), 3)
        t += e - s
    return round(keeps[-1][1] - 0.05, 3) if keeps else 0.0


def grab(src: Path, t: float, dest: Path, width: int | None = None) -> Path:
    vf = ["-vf", f"scale={width}:-2"] if width else []
    run([tool("ffmpeg"), "-v", "error", "-y", "-ss", f"{max(0.0, t):.3f}", "-i", str(src), "-frames:v", "1",
         *vf, "-q:v", "2", str(dest)])
    return dest


def _cascades():
    import cv2
    d = cv2.data.haarcascades
    return cv2.CascadeClassifier(d + "haarcascade_frontalface_default.xml"), cv2.CascadeClassifier(
        d + "haarcascade_eye_tree_eyeglasses.xml")


def face_of(img, cascades=None) -> tuple[float, float, float, float] | None:
    """The largest face as (x, y, w, h) shares of the picture, or None."""
    import cv2
    faces_c, _ = cascades or _cascades()
    h, w = img.shape[:2]
    k = 480 / max(w, h)
    small = cv2.resize(img, (max(1, int(w * k)), max(1, int(h * k)))) if k < 1 else img
    grey = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    sh, sw = grey.shape
    found = faces_c.detectMultiScale(grey, 1.1, 5, minSize=(max(24, sw // 12), max(24, sw // 12)))
    if len(found) == 0:
        return None
    x, y, fw, fh = max(found, key=lambda f: f[2] * f[3])
    return x / sw, y / sh, fw / sw, fh / sh


def score(img, cascades=None) -> tuple[float, tuple | None]:
    """Higher is a better cover frame: a face (2), both eyes open (1), sharpness (0-1)."""
    import cv2
    cascades = cascades or _cascades()
    face = face_of(img, cascades)
    grey = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = grey.shape
    region, eyes = grey, 0
    if face:
        x, y, fw, fh = (int(face[0] * w), int(face[1] * h), int(face[2] * w), int(face[3] * h))
        region = grey[y:y + fh, x:x + fw]
        top = region[: max(1, fh * 6 // 10)]
        eyes = len(cascades[1].detectMultiScale(top, 1.1, 4, minSize=(max(8, fw // 10), max(8, fw // 10))))
    sharp = float(cv2.Laplacian(region, cv2.CV_64F).var()) if region.size else 0.0
    return (2.0 if face else 0.0) + (1.0 if eyes >= 2 else 0.0) + min(1.0, math.log10(sharp + 1) / 3), face


def candidates(src: Path, keeps: list[tuple[float, float]], work: Path, n: int = 12) -> list[dict]:
    """`n` moments spread over the finished reel, each with its score: [{at, src, score}] in reel order."""
    import cv2
    total = sum(e - s for s, e in keeps)
    if total <= 0:
        return []
    cascades = _cascades()
    out = []
    for i in range(n):
        at = round(total * (i + 0.5) / n, 2)
        t = source_time(keeps, at)
        f = grab(src, t, work / f"probe_{i:02d}.jpg", width=640)
        img = cv2.imread(str(f))
        f.unlink(missing_ok=True)
        if img is None:
            continue
        s, _ = score(img, cascades)
        out.append({"at": at, "src": t, "score": round(s, 3)})
    return out


def best(cands: list[dict]) -> int:
    """Index of the best candidate; ties go to the earlier one (closer to the hook)."""
    return max(range(len(cands)), key=lambda i: (cands[i]["score"], -i)) if cands else 0


def fill(img, w: int, h: int, face=None, face_x: float = 0.5, face_y: float = 0.36):
    """Scale to cover w×h and crop, placing the face (if any) at (face_x, face_y) of the result."""
    import cv2
    ih, iw = img.shape[:2]
    k = max(w / iw, h / ih)
    sw, sh = max(w, round(iw * k)), max(h, round(ih * k))
    big = cv2.resize(img, (sw, sh), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    cx, cy = ((face[0] + face[2] / 2) * sw, (face[1] + face[3] / 2) * sh) if face else (sw / 2, sh * 0.4)
    x = int(min(max(0, cx - face_x * w), sw - w))
    y = int(min(max(0, cy - face_y * h), sh - h))
    return big[y:y + h, x:x + w]


def _ass_text(text: str) -> str:
    return visual_order(" ".join(text.replace("\\", "/").replace("{", "(").replace("}", ")").split()))


def _font(v: Vibe, text: str) -> str:
    from .scriptfont import font_for
    return font_for(text) or HEAVY.get(v.font, v.font)


def _draw_text(img_path: Path, out: Path, size: tuple[int, int], lines: list[tuple[str, str]]) -> Path:
    """Draw text with libass: each line is (an ASS style line named after its own key, text)."""
    w, h = size
    ass = out.with_suffix(".ass")
    ass.write_text("\n".join([
        "[Script Info]", "ScriptType: v4.00+", "YCbCr Matrix: None", f"PlayResX: {w}", f"PlayResY: {h}",
        "WrapStyle: 0", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        *[st for st, _ in lines], "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        *[f"Dialogue: 0,0:00:00.00,0:00:05.00,{st.split(',')[0].split(': ')[1]},,0,0,0,,{_ass_text(t)}"
          for st, t in lines], ""]), encoding="utf-8")
    run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(img_path), "-vf",
         f"format=rgb24,ass=filename='{_escape_filter_path(ass)}':fontsdir='{_escape_filter_path(FONTS)}'",
         "-frames:v", "1", "-q:v", "2", str(out)])
    ass.unlink(missing_ok=True)
    return out


def _size_for(text: str, sizes: tuple[int, int, int, int]) -> int:
    """Big type: shorter headlines get bigger (Instagram 130-200 px on 1080 wide, never smaller)."""
    n = len(text)
    return sizes[0] if n <= 12 else sizes[1] if n <= 22 else sizes[2] if n <= 36 else sizes[3]


def short(headline: str) -> str:
    """At most MAX_WORDS words and MAX_HEADLINE characters, spaces tidied."""
    return " ".join(" ".join((headline or "").split()[:MAX_WORDS])[:MAX_HEADLINE].split())


def _handle(handle: str) -> str:
    h = (handle or "").strip().lstrip("@")
    return f"@{h}" if h else ""


def instagram(img, face, headline: str, v: Vibe, out: Path, handle: str = "") -> Path:
    """1080×1920: the picture full-bleed, a soft shade at the bottom, the headline in a label inside the 4:5 area,
    the counsellor's handle small in the top corner of that area."""
    import cv2
    import numpy as np
    w, h = IG
    pic = fill(img, w, h, face, face_y=0.34).astype(np.float32)
    if headline:
        ramp = np.clip((np.arange(h, dtype=np.float32) - h * 0.45) / (h * 0.5), 0, 1) ** 1.4 * 0.62
        pic *= (1 - ramp)[:, None, None]
    base = out.with_name(out.stem + "_base.png")
    cv2.imwrite(str(base), np.clip(pic, 0, 255).astype(np.uint8))
    if not headline:
        run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(base), "-frames:v", "1", "-q:v", "2", str(out)])
        base.unlink(missing_ok=True)
        return out
    label = v.accent
    ink = max(("FFFFFF", "111111"), key=lambda c: contrast(c, label))
    size = _size_for(headline, (200, 168, 144, 130))
    lines = [(f"Style: H,{_font(v, headline)},{size},{_bgr(ink)},{_bgr(ink)},{_bgr(label)},{_bgr(label)},1,0,0,0,"
              f"100,100,0,0,3,{size // 9},0,2,90,90,{h - SAFE[1] + 70},1", headline)]
    if _handle(handle):
        lines.append((f"Style: M,{HEAVY.get(v.font, v.font)},{HANDLE_SIZE[0]},{_bgr('FFFFFF')},"
                      f"{_bgr('FFFFFF')},{_bgr('000000', 0x40)},{_bgr('000000', 0x80)},1,0,0,0,100,100,0,0,1,3,2,7,"
                      f"90,90,{SAFE[0] + 40},1", _handle(handle)))
    _draw_text(base, out, IG, lines)
    base.unlink(missing_ok=True)
    return out


def youtube(img, face, headline: str, v: Vibe, out: Path, handle: str = "") -> Path:
    """1280×720. With a headline: the vibe's background on the left with the headline and handle, the picture on the
    right (text stays 60 px from the edges and out of the bottom-right corner, where YouTube shows the time).
    Without: the picture over a blurred copy of itself, nothing cut off."""
    import cv2
    import numpy as np
    w, h = YT
    base = out.with_name(out.stem + "_base.png")
    if headline:
        canvas = cv2.imread(str(background(v, w, h, base))).astype(np.float32)
        pw = int(w * 0.58)
        pic = fill(img, pw, h, face, face_x=0.5, face_y=0.40).astype(np.float32)
        feather = np.clip(np.arange(pw, dtype=np.float32) / (pw * 0.18), 0, 1)[None, :, None]
        region = canvas[:, w - pw:]
        canvas[:, w - pw:] = region * (1 - feather) + pic * feather
        bar = np.array([int(v.accent[4:6], 16), int(v.accent[2:4], 16), int(v.accent[0:2], 16)], np.float32)
        canvas[int(h * 0.22):int(h * 0.78), 60:70] = bar
        cv2.imwrite(str(base), np.clip(canvas, 0, 255).astype(np.uint8))
        ink = max((v.text, "FFFFFF", "111111"), key=lambda c: contrast(c, v.bg[0]))
        size = _size_for(headline, (120, 100, 84, 72))
        lines = [(f"Style: H,{_font(v, headline)},{size},{_bgr(ink)},{_bgr(ink)},{_bgr('000000', 0xC0)},"
                  f"{_bgr('000000', 0xFF)},1,0,0,0,100,100,0,0,1,0,0,4,96,{pw - 20},0,1", headline)]
        if _handle(handle):
            lines.append((f"Style: M,{HEAVY.get(v.font, v.font)},{HANDLE_SIZE[1]},{_bgr(ink)},{_bgr(ink)},"
                          f"{_bgr('000000', 0xFF)},{_bgr('000000', 0xFF)},1,0,0,0,100,100,0,0,1,0,0,7,96,{pw},60,1",
                          _handle(handle)))
        _draw_text(base, out, YT, lines)
    else:
        back = cv2.GaussianBlur(fill(img, w, h, face), (0, 0), 28).astype(np.float32) * 0.6
        ih, iw = img.shape[:2]
        k = min(w / iw, h / ih)
        fw, fh = max(2, int(iw * k)), max(2, int(ih * k))
        front = cv2.resize(img, (fw, fh), interpolation=cv2.INTER_AREA)
        x, y = (w - fw) // 2, (h - fh) // 2
        back[y:y + fh, x:x + fw] = front
        cv2.imwrite(str(base), np.clip(back, 0, 255).astype(np.uint8))
        run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(base), "-frames:v", "1", "-q:v", "2", str(out)])
    base.unlink(missing_ok=True)
    return out


def make(picture: Path, headline: str, v: Vibe, out_dir: Path, handle: str = "") -> dict:
    """Both covers from one picture (a frame or an upload). Returns {"cover": path, "cover_youtube": path}.
    The handle is shown only on a designed cover (with a headline)."""
    import cv2
    img = cv2.imread(str(picture), cv2.IMREAD_COLOR)
    if img is None or min(img.shape[:2]) < 64:
        raise ValueError("unreadable picture")
    headline = short(headline)
    face = face_of(img)
    return {"cover": instagram(img, face, headline, v, out_dir / "cover.jpg", handle),
            "cover_youtube": youtube(img, face, headline, v, out_dir / "cover_youtube.jpg", handle)}


def thumbs(src: Path, cands: list[dict], out_dir: Path) -> list[Path]:
    """Small 9:16 previews of each candidate moment, cropped the way the cover would be."""
    import cv2
    paths = []
    cascades = _cascades()
    for i, c in enumerate(cands):
        f = grab(src, c["src"], out_dir / f"cand_{i:02d}_full.jpg", width=720)
        img = cv2.imread(str(f))
        f.unlink(missing_ok=True)
        if img is None:
            continue
        p = out_dir / f"cand_{i:02d}.jpg"
        cv2.imwrite(str(p), fill(img, *THUMB, face_of(img, cascades), face_y=0.34), [cv2.IMWRITE_JPEG_QUALITY, 82])
        paths.append(p)
    return paths


def first_frame(video: Path, ig_cover: Path, yt_cover: Path, out: Path, crf: int = 18) -> Path:
    """The reel with the cover over its first FIRST_FRAME seconds (sound untouched). Wide reels use the YouTube
    cover, others the Instagram one; either is fitted to the reel's size."""
    from .media import probe
    m = probe(video)
    pic = yt_cover if m.width > m.height else ig_cover
    w, h = m.width, m.height
    run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(video), "-loop", "1", "-i", str(pic), "-filter_complex",
         f"[1:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,format=yuv420p[c];"
         f"[0:v][c]overlay=enable='lt(t,{FIRST_FRAME})':shortest=1[v]",
         "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
         "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(out)])
    return out
