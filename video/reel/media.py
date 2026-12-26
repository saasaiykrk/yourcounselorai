"""Safe FFmpeg/FFprobe helpers. Commands are argument lists, never shell strings."""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

MAX_SECONDS = 600.0          # owner, 26 Dec 2026: counsellors' videos are charged by the minute, up to 10 minutes
LONG_SECONDS = 900.0         # admins only: up to 15 minutes         # owner, 24 Dec 2026: with an edit list (YouTube videos), up to 15 minutes
MIN_SECONDS = 3.0


class MediaError(Exception):
    """A problem the counsellor can act on (wrong file, too long, no sound)."""


@dataclass(frozen=True)
class Media:
    duration: float
    width: int            # as displayed (rotation applied)
    height: int
    fps: float
    has_audio: bool
    rotation: int

    @property
    def vertical(self) -> bool:
        return self.height >= self.width * 1.3


def tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise MediaError(f"{name} is not installed on this server")
    return path


class ToolError(RuntimeError):
    """FFmpeg/ffprobe exited with an error. `last` is the tool's own last error line, for the worker log."""

    def __init__(self, tool_name: str, stderr: str):
        noise = ("Terminating thread", "Conversion failed", "Error while filtering", "Nothing was written")
        lines = [ln.strip() for ln in (stderr or "").splitlines() if ln.strip() and not any(n in ln for n in noise)]
        self.tool = tool_name
        self.last = " | ".join(lines[-3:])[-400:]       # the cause sits above FFmpeg's "Terminating thread"
        super().__init__(f"{tool_name} failed: {(stderr or '')[-600:]}")


def run(args: list[str], timeout: float = 1800) -> subprocess.CompletedProcess:
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise ToolError(Path(args[0]).name, p.stderr)
    return p


def probe(path: str | Path) -> Media:
    try:
        out = run([tool("ffprobe"), "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                   str(path)], timeout=60).stdout
    except RuntimeError:
        raise MediaError("We couldn't read this video file. Please try another one.") from None
    info = json.loads(out or "{}")
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"
                  and not (s.get("disposition") or {}).get("attached_pic")), None)
    if video is None:
        raise MediaError("This file has no video")
    rotation = 0
    for side in video.get("side_data_list") or []:
        if "rotation" in side:
            rotation = int(round(float(side["rotation"])))
    rotation = rotation or int((video.get("tags") or {}).get("rotate", 0) or 0)
    w, h = int(video["width"]), int(video["height"])
    if abs(rotation) % 180 == 90:
        w, h = h, w
    num, _, den = (video.get("avg_frame_rate") or "0/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 0.0
    duration = float((info.get("format") or {}).get("duration") or video.get("duration") or 0)
    return Media(duration=duration, width=w, height=h, fps=fps,
                 has_audio=any(s.get("codec_type") == "audio" for s in streams), rotation=rotation)


def validate(m: Media, max_seconds: float = MAX_SECONDS) -> None:
    if not m.has_audio:
        raise MediaError("This video has no sound, so there is nothing to edit")
    if m.duration < MIN_SECONDS:
        raise MediaError("This video is too short (under 3 seconds)")
    if m.duration > max_seconds + 0.5:
        n = int(max_seconds // 60)
        raise MediaError(f"Videos can be up to {n} minute{'s' if n != 1 else ''} long")
    if min(m.width, m.height) < 240:
        raise MediaError("This video's picture is too small")


def extract_audio(src: str | Path, dest: str | Path) -> Path:
    """16 kHz mono WAV for speech recognition."""
    run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000",
         "-c:a", "pcm_s16le", str(dest)])
    return Path(dest)


def loudness(path: str | Path) -> dict:
    """Integrated loudness (LUFS) and true peak (dBTP) of a file's audio."""
    p = subprocess.run([tool("ffmpeg"), "-hide_banner", "-nostats", "-i", str(path), "-af",
                        "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, timeout=600)
    text = p.stderr
    blob = text[text.rfind("{"): text.rfind("}") + 1]
    data = json.loads(blob)
    return {"lufs": float(data["input_i"]), "true_peak": float(data["input_tp"]),
            "lra": float(data["input_lra"]), "thresh": float(data["input_thresh"])}
