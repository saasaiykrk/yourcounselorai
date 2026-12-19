"""Understand the footage before editing (handover §4–5): what kind of recording it is, how good it is, and where
the speaker sits in the frame. Everything here is a measured estimate with a confidence; the counsellor can
override the source type. Frames are sampled (about 1 per second, at most 40), so long videos stay cheap."""
from __future__ import annotations

import json
import statistics
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .media import Media, tool

SOURCES = ("mobile_selfie", "mobile_rear", "camera", "webcam", "screen_recording", "unknown")


@dataclass
class Face:
    cx: float          # centre, 0–1 of frame width/height
    cy: float
    h: float           # face height as a share of frame height


@dataclass
class Analysis:
    source: str
    source_confidence: float
    faces_seen: float                      # share of sampled frames with a face
    people: int                            # most faces seen in one frame
    face: Face | None                      # typical (median) face position
    shot: str                              # close_up | medium_close_up | medium | wide | no_person
    subject_side: str                      # left | centre | right | none
    free_side: str                         # where graphics fit best: left | right | top | bottom
    sharpness: float                       # Laplacian variance (higher = sharper)
    brightness: float                      # mean luma 0–255
    warnings: list[str] = field(default_factory=list)

    def to_json(self) -> dict:
        d = asdict(self)
        d["face"] = asdict(self.face) if self.face else None
        return d


def _frames(src: Path, m: Media, max_frames: int = 40, width: int = 480):
    """Yield sampled frames as numpy arrays (BGR), rotation applied by FFmpeg."""
    import numpy as np
    n = max(3, min(max_frames, int(m.duration)))
    fps = n / max(m.duration, 0.1)
    h = int(round(width * m.height / m.width / 2) * 2)
    p = subprocess.run([tool("ffmpeg"), "-v", "error", "-i", str(src), "-vf", f"fps={fps:.4f},scale={width}:{h}",
                        "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True, timeout=600)
    raw, size = p.stdout, width * h * 3
    for i in range(len(raw) // size):
        yield np.frombuffer(raw[i * size:(i + 1) * size], dtype=np.uint8).reshape(h, width, 3)


def _tags(src: Path) -> dict:
    out = subprocess.run([tool("ffprobe"), "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                          str(src)], capture_output=True, text=True, timeout=60).stdout
    info = json.loads(out or "{}")
    tags = {k.lower(): str(v) for k, v in ((info.get("format") or {}).get("tags") or {}).items()}
    for s in info.get("streams", []):
        tags.update({k.lower(): str(v) for k, v in (s.get("tags") or {}).items()})
    return tags


def classify(m: Media, tags: dict, faces_seen: float, face: Face | None) -> tuple[str, float]:
    """Best guess of the recording source, with a confidence. Never claims a camera model."""
    text = " ".join(tags.values()).lower()
    phone = any(k in tags for k in ("com.apple.quicktime.make", "com.android.version")) or any(
        w in text for w in ("iphone", "android", "samsung", "pixel", "xiaomi", "oneplus", "vivo", "oppo", "realme"))
    if faces_seen < 0.15 and m.fps <= 61:
        return ("screen_recording", 0.55) if (m.width, m.height) in {(1920, 1080), (2560, 1440), (1280, 720),
                                                                      (3840, 2160), (1440, 900)} else ("unknown", 0.3)
    if phone:
        if face and face.h >= 0.28:
            return "mobile_selfie", 0.8
        return "mobile_rear", 0.6
    if m.vertical:
        return ("mobile_selfie", 0.55) if face and face.h >= 0.28 else ("mobile_rear", 0.45)
    if (m.width, m.height) in {(640, 480), (640, 360), (1280, 720), (960, 540)} and m.fps <= 30.5:
        return "webcam", 0.5
    if m.width >= 1920 and m.fps in (23.976, 24.0, 25.0, 50.0, 29.97, 59.94) and not m.vertical:
        return "camera", 0.45
    return "unknown", 0.3


def shot_size(face: Face | None) -> str:
    if face is None:
        return "no_person"
    if face.h >= 0.38:
        return "close_up"
    if face.h >= 0.22:
        return "medium_close_up"
    if face.h >= 0.12:
        return "medium"
    return "wide"


def analyze(src: str | Path, m: Media) -> Analysis:
    import cv2
    det = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    faces, counts, sharp, bright = [], [], [], []
    for frame in _frames(Path(src), m):
        grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        sharp.append(float(cv2.Laplacian(grey, cv2.CV_64F).var()))
        bright.append(float(grey.mean()))
        H, W = grey.shape
        found = det.detectMultiScale(grey, scaleFactor=1.1, minNeighbors=6, minSize=(max(24, H // 14),) * 2)
        counts.append(len(found))
        if len(found):
            x, y, w, h = max(found, key=lambda f: f[2] * f[3])
            faces.append(Face((x + w / 2) / W, (y + h / 2) / H, h / H))
    n = max(1, len(counts))
    seen = sum(1 for c in counts if c) / n
    face = None
    if faces and seen >= 0.3:
        face = Face(round(statistics.median(f.cx for f in faces), 3), round(statistics.median(f.cy for f in faces), 3),
                    round(statistics.median(f.h for f in faces), 3))
    source, conf = classify(m, _tags(Path(src)), seen, face)
    side = "none" if face is None else ("left" if face.cx < 0.4 else "right" if face.cx > 0.6 else "centre")
    free = {"left": "right", "right": "left"}.get(side, "bottom" if (face and face.cy < 0.5) else "top")
    a = Analysis(source, conf, round(seen, 2), max(counts or [0]), face, shot_size(face), side, free,
                 round(statistics.median(sharp or [0]), 1), round(statistics.median(bright or [0]), 1))
    if min(m.width, m.height) < 720:
        a.warnings.append("low_resolution")
    if a.brightness < 60:
        a.warnings.append("too_dark")
    elif a.brightness > 200:
        a.warnings.append("too_bright")
    if a.sharpness < 40 and face is not None:
        a.warnings.append("soft_or_blurry")
    if a.people > 1:
        a.warnings.append("more_than_one_person")
    return a


WARNING_TEXT = {"low_resolution": "Low resolution: record in 1080p for a sharper reel.",
                "too_dark": "The video is dark: face a window or a lamp.",
                "too_bright": "The video is very bright: avoid direct sunlight behind or on you.",
                "soft_or_blurry": "The picture looks soft: clean the lens and keep the phone steady.",
                "more_than_one_person": "More than one person is visible. Make sure no client appears.",
                "audio_clipping": "The sound is distorted in places: keep the phone a little further away.",
                "noisy_audio": "There is background noise: a quieter room will sound better."}
