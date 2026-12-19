"""One reel, start to finish. Each step writes its result to the job folder so a failed job can resume and
every decision can be reviewed or undone. The original upload is only ever read."""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import captions, render
from .align import apply_corrections, apply_spellings, compare
from .analyze import WARNING_TEXT, analyze
from .brain import END_CARD_SECONDS, make_plan, timed_graphics, zooms
from .edl import EDL, Settings, plan
from .graphics import Brand, Place, render_events
from .graphics import styles as gfx_styles
from .layout import output_for, plan_frame, zones
from .media import Media, extract_audio, loudness, probe, validate
from .transcribe import Transcriber, Word

STEPS = ["inspect", "transcribe", "plan", "render", "check"]
MODES = ("edited", "full")


def quality_check(out: Path, edl: EDL, size: tuple[int, int] = (1080, 1920), extra: float = 0.0) -> dict:
    """Measured checks on the finished file (video/docs/EDITORIAL_INTELLIGENCE_SPEC.md, quality checks)."""
    m = probe(out)
    lv = loudness(out)
    expect = round(edl.output_duration() + extra, 3)
    checks = {
        "size_matches_output": (m.width, m.height) == tuple(size),
        "has_sound": m.has_audio,
        "duration_matches_edit": abs(m.duration - expect) <= 0.25,
        "loudness_-14_lufs": abs(lv["lufs"] - render.TARGET_LUFS) <= 1.0,
        "true_peak_ok": lv["true_peak"] <= -1.0,
    }
    return {"passed": all(checks.values()), "checks": checks, "duration": round(m.duration, 2),
            "expected_duration": expect, "lufs": lv["lufs"], "true_peak": lv["true_peak"],
            "size": f"{m.width}x{m.height}"}


def run(src: str | Path, job: str | Path, transcriber: Transcriber, *, language: str | None = None,
        settings: Settings | None = None, style: captions.CaptionStyle | str | None = None,
        words: list[Word] | None = None, mode: str = "edited", on_step=None, shape: str | None = "9:16",
        preset: str = "clean_expert", intensity: str = "dynamic", end_card: dict | None = None,
        brand: Brand | None = None, script: str | None = None, spellings: list[str] | None = None,
        corrections: dict | None = None, ai=None, guard=None, analyse: bool = True) -> dict:
    """One reel. mode "edited" trims pauses, fillers and retakes; "full" keeps every second (captions and small
    graphics only). `shape`: 9:16, 16:9, 1:1, 4:5 or "original"/None (keep the source's shape)."""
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
    a = analyze(src, m) if analyse else None
    src_audio = loudness(src)
    warnings = list(a.warnings) if a else []
    if src_audio["true_peak"] > -0.3:
        warnings.append("audio_clipping")
    out = output_for(shape, m)
    frame = plan_frame(m, a, out)
    done("inspect", duration=round(m.duration, 2), size=f"{m.width}x{m.height}", fps=round(m.fps, 2),
         rotation=m.rotation, analysis=a.to_json() if a else None, warnings=warnings,
         warning_text=[WARNING_TEXT[w] for w in warnings if w in WARNING_TEXT], output=out.name,
         output_size=f"{out.w}x{out.h}", framing=frame.mode)

    if words is None:
        audio = extract_audio(src, job / "speech.wav")
        words = transcriber.words(str(audio), language=language)
        audio.unlink(missing_ok=True)
    words, respelled = apply_spellings(words, spellings or [])
    words = apply_corrections(words, corrections or {})
    (job / "transcript.json").write_text(json.dumps([w.to_json() for w in words], ensure_ascii=False))
    info = {"words": len(words), "respelled": respelled}
    if script:
        info["script_check"] = compare(words, script)
    done("transcribe", **info)

    edl = (plan(words, m.duration, settings) if mode == "edited"
           else EDL(m.duration, sorted(words, key=lambda w: w.start), []))
    (job / "edl.json").write_text(json.dumps(edl.to_json(), ensure_ascii=False))
    kinds: dict[str, int] = {}
    for c in edl.cuts:
        kinds[c.kind] = kinds.get(c.kind, 0) + 1
    editing = make_plan(edl, preset, intensity, ai=ai, guard=guard)
    items = timed_graphics(editing, edl, end_card)
    (job / "plan.json").write_text(json.dumps({**editing.to_json(), "timed": items}, ensure_ascii=False))
    done("plan", cuts=kinds, to_review=sum(c.review for c in edl.cuts), output_duration=edl.output_duration(),
         editor=editing.source, graphics=[g["component"] for g in items], emphasis=len(editing.emphasis),
         dropped=editing.dropped)

    z = zones(out, frame)
    b = brand or Brand()
    place = Place(out.w, out.h, z.graphic_x, z.graphic_y, z.graphic_w)
    ass_path = job / "captions.ass"
    ass_path.write_text(captions.ass(
        edl, style or editing.caption_style, size=(out.w, out.h), caption_y=z.caption_y,
        captions_top=z.captions_top, emphasis=editing.emphasis,
        extra_styles=gfx_styles(b, min(out.w, out.h) / 1080), extra_events=render_events(items, place, b)),
        encoding="utf-8")
    final = job / "reel_1080.mp4"
    hold = END_CARD_SECONDS if end_card else 0.0
    info = render.render(src, m, edl, ass_path, final, out, frame, zooms(editing, edl), hold=hold)
    render.small_copy(final, job / "reel_720.mp4")
    render.cover(final, min(1.0, edl.output_duration() / 2), job / "cover.jpg")
    if editing.post_caption:
        (job / "post_caption.txt").write_text(editing.post_caption, encoding="utf-8")
    done("render", **info)

    report["post_caption"] = editing.post_caption       # the counsellor's own words, summarised; guard-checked
    report["quality"] = quality_check(final, edl, (out.w, out.h), extra=hold)
    done("check", passed=report["quality"]["passed"])
    report["seconds"] = round(time.monotonic() - t0, 1)
    (job / "report.json").write_text(json.dumps(report, indent=2))
    return report
