"""Real preview pictures for AI Reel Studio's choices (owner, 25 December 2026: "show how it will really look").

Runs our own editor on one sample clip, once per look x format and once per caption style, and saves a frame from
each finished reel. Nothing is drawn by hand: each picture is the editor's real output.

    python -m video.tools.make_style_previews PHOTO_OR_VIDEO OUT_DIR [WIDE_PHOTO_OR_VIDEO]

PHOTO_OR_VIDEO: a person facing the camera. A photo is turned into an 8-second upright clip. The app's pictures use
photos the owner supplied (25 Dec 2026). WIDE_PHOTO_OR_VIDEO (optional) shows the "As recorded" format."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from video.reel.media import tool
from video.reel.pipeline import run
from video.reel.transcribe import Word

LOOKS = ["clean_explainer", "hype_punch", "calm_story", "noor", "news_desk", "desi_masti", "midnight_premium",
         "explainer_doc", "dark_cinematic", "sketch_flow", "layer_cut"]
FORMATS = {"full": "full", "stage": "stage"}
CAPTIONS = ["bold", "clean", "calm", "highlight", "one_word", "subtitle"]
TEXT = ("Feeling anxious before sleep? Try this tonight. Write three worries down. Then breathe slowly for one "
        "minute. Your mind will feel calmer.")
GRAB_AT = 3.2                       # seconds into the finished reel: captions on screen


class Script:
    def __init__(self, words):
        self._w = words

    def words(self, audio_path, language=None, **_):
        return list(self._w)


def words() -> list[Word]:
    out, t = [], 0.4
    for w in TEXT.split():
        d = 0.18 + 0.04 * len(w)
        out.append(Word(w, round(t, 2), round(t + d, 2)))
        t += d + (0.45 if w[-1] in ".?" else 0.08)
    return out


def clip(src: Path, dest: Path, ws: list[Word], size: str = "720:1280") -> None:
    seconds = ws[-1].end + 0.8
    w, h = size.split(":")
    on = "+".join(f"between(t,{w.start},{w.end})" for w in ws)
    photo = src.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")
    picture = ["-loop", "1", "-i", str(src)] if photo else ["-i", str(src)]
    subprocess.run([tool("ffmpeg"), "-v", "error", "-y", *picture,
                    "-f", "lavfi", "-i", f"sine=frequency=200:sample_rate=48000:duration={seconds}",
                    "-filter_complex",
                    f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps=25,format=yuv420p[v];"
                    f"[1:a]volume=0.3,volume=enable='not({on})':volume=0[a]",
                    "-map", "[v]", "-map", "[a]", "-t", f"{seconds}", "-c:v", "libx264", "-preset", "ultrafast",
                    "-c:a", "aac", str(dest)], check=True, capture_output=True)


def frame(video: Path, dest: Path, at: float = GRAB_AT) -> None:
    subprocess.run([tool("ffmpeg"), "-v", "error", "-y", "-ss", f"{at}", "-i", str(video), "-frames:v", "1",
                    "-vf", "scale='if(gt(iw,ih),640,360)':-2", str(dest)], check=True, capture_output=True)


def main(src: str, out: str, wide: str | None = None) -> None:
    out_dir = Path(out)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp())
    try:
        ws = words()
        sample = tmp / "sample.mp4"
        clip(Path(src), sample, ws)
        jobs = [(f"look_{lk}_{fm}", dict(preset=lk, layout=fm)) for lk in LOOKS for fm in FORMATS]
        jobs += [(f"caption_{c}", dict(preset="clean_explainer", layout="full", style=c)) for c in CAPTIONS]
        runs = [(sample, name, kw) for name, kw in jobs]
        if wide:                                   # "As recorded": a wide video keeps its own shape
            wide_clip = tmp / "wide.mp4"
            clip(Path(wide), wide_clip, ws, size="1280:720")
            runs.append((wide_clip, "format_original", dict(preset="clean_explainer", layout="full", shape="original")))
        for video, name, kw in runs:
            job = tmp / name
            run(video, job, Script(ws), music="off", studio_voice=False, mode="full", **kw)
            frame(job / "reel_1080.mp4", out_dir / f"{name}.jpg")
            shutil.rmtree(job, ignore_errors=True)
            print("made", name, flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
