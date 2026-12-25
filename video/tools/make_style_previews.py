"""Real preview pictures for AI Reel Studio's choices (owner, 25 December 2026: "show how it will really look").

Runs our own editor on one sample clip, once per look x format and once per caption style, and saves a frame from
each finished reel. Nothing is drawn by hand: each picture is the editor's real output.

    python -m video.tools.make_style_previews PHOTO[,PHOTO2] mobile/assets/reel_previews [WIDE_PHOTO]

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


def frame(video: Path, dest: Path, at: float = GRAB_AT, crop: tuple[float, float] | None = None) -> None:
    """One frame, 240 px wide (the app's cards). `crop`: keep only this band of the height (0..1), e.g. the
    caption area."""
    vf = "scale='if(gt(iw,ih),480,240)':-2"
    if crop:
        vf = f"crop=iw:ih*{crop[1] - crop[0]:.3f}:0:ih*{crop[0]:.3f}," + vf
    subprocess.run([tool("ffmpeg"), "-v", "error", "-y", "-ss", f"{at}", "-i", str(video), "-frames:v", "1",
                    "-q:v", "5", "-vf", vf, str(dest)], check=True, capture_output=True)


STRIP = (1.2, 6.6, 9.3)            # the opening question, a caption with a number, an icon scene
CAPTION_BAND = (0.58, 0.9)          # where full-screen captions sit


def main(photos: str, out: str, wide: str | None = None) -> None:
    """`photos`: one or more comma-separated pictures; the looks take turns so neighbouring cards differ."""
    out_dir = Path(out)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp())
    try:
        ws = words()
        samples = []
        for i, p in enumerate(photos.split(",")):
            samples.append(tmp / f"sample{i}.mp4")
            clip(Path(p), samples[-1], ws)

        def make(video, name, grabs, **kw):
            job = tmp / name
            run(video, job, Script(ws), music="off", studio_voice=False, mode="full", **kw)
            for dest, at, crop in grabs:
                frame(job / "reel_1080.mp4", out_dir / dest, at, crop)
            shutil.rmtree(job, ignore_errors=True)
            print("made", name, flush=True)

        for i, lk in enumerate(LOOKS):
            video = samples[i % len(samples)]
            make(video, f"{lk}_full", [(f"look_{lk}_full_{k + 1}.jpg", t, None) for k, t in enumerate(STRIP)],
                 preset=lk, layout="full")
            make(video, f"{lk}_stage", [(f"look_{lk}_stage.jpg", STRIP[1], None)], preset=lk, layout="stage")
        for i, c in enumerate(CAPTIONS):
            make(samples[i % len(samples)], f"caption_{c}", [(f"caption_{c}.jpg", GRAB_AT, CAPTION_BAND)],
                 preset="clean_explainer", layout="full", style=c)
        make(samples[0], "format_full", [("format_full.jpg", STRIP[1], None)], preset="clean_explainer",
             layout="full")
        make(samples[0], "format_stage", [("format_stage.jpg", STRIP[1], None)], preset="clean_explainer",
             layout="stage")
        if wide:                                   # "As recorded": a wide video keeps its own shape
            wide_clip = tmp / "wide.mp4"
            clip(Path(wide), wide_clip, ws, size="1280:720")
            make(wide_clip, "format_original", [("format_original.jpg", GRAB_AT, None)],
                 preset="clean_explainer", layout="full", shape="original")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
