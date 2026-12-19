"""One reel, start to finish. Each step writes its result to the job folder so a failed job can resume and
every decision can be reviewed or undone. The original upload is only ever read."""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import captions, render
from .edl import EDL, Settings, plan
from .media import Media, extract_audio, loudness, probe, validate
from .transcribe import Transcriber, Word

STEPS = ["inspect", "transcribe", "plan", "render", "check"]
MODES = ("edited", "full")


def quality_check(out: Path, edl: EDL) -> dict:
    """Measured checks on the finished file (video/docs/EDITORIAL_INTELLIGENCE_SPEC.md, quality checks)."""
    m = probe(out)
    lv = loudness(out)
    expect = edl.output_duration()
    checks = {
        "size_1080x1920": (m.width, m.height) == (1080, 1920),
        "has_sound": m.has_audio,
        "duration_matches_edit": abs(m.duration - expect) <= 0.25,
        "loudness_-14_lufs": abs(lv["lufs"] - render.TARGET_LUFS) <= 1.0,
        "true_peak_ok": lv["true_peak"] <= -1.0,
    }
    return {"passed": all(checks.values()), "checks": checks, "duration": round(m.duration, 2),
            "expected_duration": expect, "lufs": lv["lufs"], "true_peak": lv["true_peak"]}


def run(src: str | Path, job: str | Path, transcriber: Transcriber, *, language: str | None = None,
        settings: Settings | None = None, style: captions.CaptionStyle | None = None,
        words: list[Word] | None = None, mode: str = "edited", on_step=None) -> dict:
    """mode "edited": trim pauses, fillers and retakes. mode "full": the counsellor's video exactly as recorded,
    nothing cut, only captions (and, from Phase 3, small graphics that never replace the speaker)."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    src, job = Path(src), Path(job)
    job.mkdir(parents=True, exist_ok=True)
    report: dict = {"mode": mode, "steps": {}}
    t0 = time.monotonic()

    def done(step: str, **info):
        report["steps"][step] = {"seconds": round(time.monotonic() - t0, 1), **info}
        if on_step and step != STEPS[-1]:
            on_step(STEPS[STEPS.index(step) + 1])     # the step now starting, for the progress screen

    if on_step:
        on_step(STEPS[0])
    m: Media = probe(src)
    validate(m)
    done("inspect", duration=round(m.duration, 2), size=f"{m.width}x{m.height}", fps=round(m.fps, 2),
         rotation=m.rotation)

    if words is None:
        audio = extract_audio(src, job / "speech.wav")
        words = transcriber.words(str(audio), language=language)
        audio.unlink(missing_ok=True)
    (job / "transcript.json").write_text(json.dumps([w.to_json() for w in words], ensure_ascii=False))
    done("transcribe", words=len(words))

    edl = (plan(words, m.duration, settings) if mode == "edited"
           else EDL(m.duration, sorted(words, key=lambda w: w.start), []))
    (job / "edl.json").write_text(json.dumps(edl.to_json(), ensure_ascii=False))
    kinds: dict[str, int] = {}
    for c in edl.cuts:
        kinds[c.kind] = kinds.get(c.kind, 0) + 1
    done("plan", cuts=kinds, to_review=sum(c.review for c in edl.cuts),
         output_duration=edl.output_duration())

    ass_path = job / "captions.ass"
    ass_path.write_text(captions.ass(edl, style), encoding="utf-8")
    final = job / "reel_1080.mp4"
    info = render.render(src, m, edl, ass_path, final)
    render.small_copy(final, job / "reel_720.mp4")
    render.cover(final, min(1.0, edl.output_duration() / 2), job / "cover.jpg")
    done("render", **info)

    report["quality"] = quality_check(final, edl)
    done("check", passed=report["quality"]["passed"])
    report["seconds"] = round(time.monotonic() - t0, 1)
    (job / "report.json").write_text(json.dumps(report, indent=2))
    return report
