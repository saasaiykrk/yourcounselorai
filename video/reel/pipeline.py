"""One reel, start to finish. Each step writes its result to the job folder so a failed job can resume and
every decision can be reviewed or undone. The original upload is only ever read."""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from dataclasses import replace

from app.growth.languages import CORE as CORE_LANGUAGES  # key words need word lists: en, hi, hinglish
from . import captions, cover as cover_kit, editlist, finishing, render, scenes as scene_kit, spoken_notes, vibes
from .align import apply_corrections, apply_spellings, compare
from .analyze import WARNING_TEXT, analyze
from .brain import END_CARD_SECONDS, Plan, make_plan, preset_for, timed_graphics, timed_scenes, zooms
from .edl import EDL, Settings, plan
from .graphics import Brand, Place, render_events
from .graphics import styles as gfx_styles
from .layout import output_for, place_captions, plan_frame, plan_stage, zones
from .media import MAX_SECONDS, Media, extract_audio, loudness, probe, validate
from .transcribe import Transcriber, Word, hints_for, listen

LOG = logging.getLogger("reel.pipeline")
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


def caption_look(name: str | captions.CaptionStyle, v: vibes.Vibe, on_stage: bool) -> captions.CaptionStyle:
    """A caption style in the vibe's colours. On the stage the captions sit on the vibe's background; over the
    video they are white with a dark outline."""
    st = name if isinstance(name, captions.CaptionStyle) else captions.STYLES.get(name, captions.STYLES["highlight"])
    st = replace(st, highlight=v.accent)
    if v.font == "Kalam" and not st.box:
        st = replace(st, font="Kalam")
    if not on_stage:
        # Owner, 25 Dec 2026: over the video the captions were too small and some (Calm) had no edge, so they were
        # lost on busy backgrounds. Larger, fewer words a line, and always a dark edge and shadow.
        st = replace(st, size=round(st.size * 1.2), max_chars=max(10, round(st.max_chars / 1.2)))
        if st.box:
            return st
        return replace(st, outline=max(st.outline, 6), shadow=max(st.shadow, 3), outline_colour="000000")
    # The stage has room (live, 1.1x left a third of the lower half empty): much larger words, fewer per line.
    st = replace(st, size=round(st.size * 1.4), max_chars=max(10, round(st.max_chars / 1.3)))
    light = vibes.luminance(v.bg[0]) > 0.6
    if st.box:
        return replace(st, colour="FFFFFF", box_colour=v.primary, box_alpha=0x10)
    if light:
        return replace(st, colour=v.text, outline_colour="FFFFFF", outline=max(2, st.outline // 2), shadow=0,
                       highlight=v.accent if vibes.luminance(v.accent) < 0.75 else v.primary)
    return replace(st, colour=v.text, outline_colour="000000")


def default_cover(src: Path, keeps: list[tuple[float, float]], headline: str, vibe, job: Path,
                  handle: str = "") -> dict:
    """The designed cover (the best moment of the speaker + the headline, both sizes) and the moments to pick from
    (cand_XX.jpg). Returns report["cover"]: what the app shows and what a new cover is made from."""
    cands = cover_kit.candidates(src, keeps, job)
    i = cover_kit.best(cands)
    pic = cover_kit.grab(src, cands[i]["src"] if cands else 0.5, job / "cover_src.jpg")
    cover_kit.make(pic, headline, vibe, job, handle)
    pic.unlink(missing_ok=True)
    cover_kit.thumbs(src, cands, job)
    return {"headline": cover_kit.short(headline), "source": "design", "frame": i, "best": i, "first_frame": False, "version": 1,
            "candidates": [{"at": c["at"], "src": c["src"]} for c in cands]}


def run(src: str | Path, job: str | Path, transcriber: Transcriber, *, language: str | None = None,
        settings: Settings | None = None, style: captions.CaptionStyle | str | None = None,
        words: list[Word] | None = None, mode: str = "edited", on_step=None, shape: str | None = "9:16",
        preset: str = "clean_expert", intensity: str = "dynamic", end_card: dict | None = None,
        brand: Brand | None = None, script: str | None = None, spellings: list[str] | None = None,
        corrections: dict | None = None, ai=None, guard=None, analyse: bool = True, music: str | None = "auto",
        music_level: str = "medium", max_seconds: float = MAX_SECONDS,
        logo: Path | None = None, keep_colour: bool = False, framing: str = "auto", layout: str = "auto",
        custom_colours: bool = False, notes: str = "", studio_voice: bool = True,
        edit_list: str | None = None, allowed_numbers: set[str] | None = None, caption_words: str = "all",
        caption_place: str = "auto") -> dict:
    """One reel. mode "edited" trims pauses, fillers and retakes; "full" keeps every second (captions and small
    graphics only). `shape`: 9:16, 16:9, 1:1, 4:5 or "original"/None (keep the source's shape).
    `preset`: a vibe (vibes.py) or an older style name. `layout`: auto (the vibe's), stage or full; stage needs a
    vertical shape. `custom_colours`: the Brand Kit's colours instead of the vibe's. `style`: a caption style
    (default: the vibe's). `notes`: the counsellor's notes for the AI editor. `edit_list`: the counsellor's own
    shot list (editlist.py): it replaces the AI editor (no AI, no tokens) and allows videos up to 15 minutes;
    `allowed_numbers`: the crisis register's numbers, the only ones a helpline card may show."""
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
    rows = editlist.parse(edit_list) if edit_list else None
    m: Media = probe(src)
    validate(m, max_seconds)                          # 1 minute; admins up to 15 (set by the server)
    a = analyze(src, m) if analyse else None
    src_audio = loudness(src)
    warnings = list(a.warnings) if a else []
    if src_audio["true_peak"] > -0.3:
        warnings.append("audio_clipping")
    out = output_for(shape, m)
    _, vibe = preset_for(preset)
    b0 = brand or Brand()
    if custom_colours and brand is not None:
        vibe = replace(vibe, primary=b0.primary, accent=b0.accent)
    # Owner, 25 Dec 2026: an upright (9:16) recording stays full screen unless the counsellor picks the box; the
    # vibe's box is for wide videos made into a reel, where it fills the empty space instead of cutting people off.
    use_stage = not rows and out.vertical and (
        layout == "stage" or (layout == "auto" and vibe.layout == "stage" and not m.vertical))
    stage = vibes.stage_geometry(out.w, out.h) if use_stage else None
    if stage:
        frame = plan_stage(m, a, out, (stage.box_x, stage.box_y, stage.box_w, stage.box_h, stage.radius))
    else:
        frame = plan_frame(m, a, out, framing)
    done("inspect", duration=round(m.duration, 2), size=f"{m.width}x{m.height}", fps=round(m.fps, 2),
         rotation=m.rotation, analysis=a.to_json() if a else None, warnings=warnings,
         warning_text=[WARNING_TEXT[w] for w in warnings if w in WARNING_TEXT], output=out.name,
         output_size=f"{out.w}x{out.h}", framing=frame.mode)

    if words is None:
        audio = extract_audio(src, job / "speech.wav")
        words = listen(transcriber, str(audio), language, hints_for(spellings, script, notes))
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
    spoken = spoken_notes.apply(edl, spoken_notes.find(edl.words), settings)   # "Editor, cut that" etc.
    if spoken.report["notes"]:
        report["spoken_notes"] = spoken.report
    (job / "edl.json").write_text(json.dumps(edl.to_json(), ensure_ascii=False))
    direct = None
    if rows:
        placed, missing = editlist.locate(rows, edl.words)
        held = editlist.keep_pauses(placed, edl.words)
        edl.cuts = [c for c in edl.cuts if not (c.kind == "pause" and any(a < c.end and c.start < b for a, b in held))]
        direct = editlist.directions(rows, placed, missing, edl, b0.name, allowed_numbers)
        report["edit_list"] = direct.report
    kinds: dict[str, int] = {}
    for c in edl.cuts:
        kinds[c.kind] = kinds.get(c.kind, 0) + 1
    if direct is not None:                            # the counsellor's list: no AI planner, no jump-cut punch
        editing = Plan(preset_for(preset)[0].caption, punch=1.0, source="edit_list")
        if any(g["component"] == "end_screen" for g in direct.graphics):
            end_card = None
        items = timed_graphics(editing, edl, end_card) + direct.graphics
        shots = []
    else:
        editing = make_plan(edl, preset, intensity, ai=ai, guard=guard, notes=notes, stage=bool(stage))
        items = timed_graphics(editing, edl, end_card)
        shots = timed_scenes(editing, edl)
    (job / "plan.json").write_text(json.dumps({**editing.to_json(), "timed": items, "timed_scenes": shots},
                                              ensure_ascii=False))
    done("plan", cuts=kinds, to_review=sum(c.review for c in edl.cuts), output_duration=edl.output_duration(),
         editor=editing.source, graphics=[g["component"] for g in items], emphasis=len(editing.emphasis),
         dropped=editing.dropped, scenes=len(shots), filled=editing.filled, vibe=vibe.key,
         layout="stage" if stage else "full")

    z = place_captions(zones(out, frame, stage), out, caption_place, stage)   # the counsellor's choice
    b = Brand(primary=vibe.primary, accent=vibe.accent, text=vibe.text if stage else "FFFFFF", font=vibe.font,
              body_font=vibe.body_font, name=b0.name, handle=b0.handle)
    place = Place(out.w, out.h, z.graphic_x, z.graphic_y, z.graphic_w)
    cap = caption_look(style or vibe.caption, vibe, on_stage=bool(stage))
    scale = min(out.w, out.h) / 1080
    events = render_events(items, place, b) + scene_kit.scene_events(shots, out.w, out.h, vibe, z.captions_top)
    if stage:
        events += scene_kit.title_events(editing.topic, edl.output_duration(), shots, stage, out.w, vibe)
    ass_path = job / "captions.ass"
    ass_path.write_text(captions.ass(
        edl, cap, size=(out.w, out.h), caption_y=z.caption_y,
        captions_top=z.captions_top, emphasis=editing.emphasis, key_only=caption_words == "key" and (language or "en") in CORE_LANGUAGES,
                       key_topic=editing.topic,
        extra_styles=gfx_styles(b, scale) + scene_kit.scene_styles(vibe, scale), extra_events=events),
        encoding="utf-8")
    stage_bg = stage_mask = None
    if stage:
        box = (stage.box_x, stage.box_y, stage.box_w, stage.box_h, stage.radius)
        stage_bg = vibes.background(vibe, out.w, out.h, job / "stage_bg.png", box=box)
        stage_mask = vibes.rounded_mask(stage.box_w, stage.box_h, stage.radius, job / "stage_mask.png")
    overlays = scene_kit.overlays(shots, vibe, out.w, out.h, job, z.captions_top)
    final = job / "reel_1080.mp4"
    hold = END_CARD_SECONDS if end_card else 0.0
    if direct is not None:                            # an end screen that runs past the last word: hold the frame
        hold = max([hold] + [g["end"] - edl.output_duration() for g in direct.graphics])
    total = edl.output_duration() + hold
    chosen = next((t for t in finishing.library() if t["id"] == music), None)     # a track from our library
    why = "chosen by the counsellor"
    if chosen:
        mood = chosen["mood"]
    elif music == "auto":                             # the editor chooses from what is said (no AI)
        mood, why = finishing.choose_mood([w.text for w, _, _ in edl.kept_words()], edl.output_duration(),
                                          finishing.PRESET_MUSIC.get(preset, vibe.music))
    else:
        mood = music if music in finishing.MUSIC_MOODS or any(t["mood"] == music for t in finishing.library()) \
            else None
    bed = (finishing.music(mood, total, job / "music.wav", track=music, seed=str(job), level=music_level)
           if mood else None)
    track = finishing.pick(music, mood, str(job)) if mood else None
    cues = []
    for t, kind in finishing.sfx_cues(items, intensity, preset, shots, quiet=not vibe.sfx):
        if direct is not None and any(a <= t <= b for a, b in direct.no_effects):
            continue
        path = job / f"sfx_{kind}.wav"
        if not path.exists():
            finishing.sfx(kind, path)
        cues.append((t, path))
    colour = ",".join(x for x in (finishing.colour_filter(a.brightness if a else None, keep_colour), vibe.grade)
                      if x)
    plain = job / "reel_1080_nomusic.mp4" if bed else final
    info = render.render(src, m, edl, ass_path, plain, out, frame, zooms(editing, edl), hold=hold, colour=colour,
                         logo=logo, sfx=cues, stage_bg=stage_bg, stage_mask=stage_mask, scenes=overlays,
                         studio_voice=studio_voice,
                         slow_zooms=((direct.slow_zooms if direct else []) + spoken_notes.to_output(edl, spoken.zooms))
                         or None)
    if bed:                                           # with our music; the music-free copy is kept for Instagram
        finishing.add_music(plain, bed, final, quiet=((direct.no_music if direct else [])
                                                      + spoken_notes.to_output(edl, spoken.quiet)) or None)
    info.update(music=mood, music_why=why if mood else None, track=track["name"] if track else None, sound_effects=len(cues), colour=bool(colour), logo=logo is not None)
    for f in [job / "music.wav", *job.glob("sfx_*.wav"), job / "stage_bg.png", job / "stage_mask.png",
              job / "scene_bg.png"]:
        f.unlink(missing_ok=True)
    render.small_copy(final, job / "reel_720.mp4")
    headline = editing.topic if editing.topic and (guard is None or guard({"on_screen": editing.topic})) else ""
    try:
        report["cover"] = default_cover(src, edl.keeps(), headline, vibe, job,
                                        (end_card or {}).get("handle") or b0.handle)
    except Exception as e:                            # a cover problem never costs the reel: the old frame grab
        LOG.warning("designed cover skipped: %s", type(e).__name__)
        hook = next((g for g in items if g["component"] in ("title", "question")), None)
        render.cover(final, (hook["start"] + 0.6) if hook else min(1.2, edl.output_duration() / 2), job / "cover.jpg")
    if editing.post_caption:
        (job / "post_caption.txt").write_text(editing.post_caption, encoding="utf-8")
    done("render", **info)

    report["post_caption"] = editing.post_caption       # the counsellor's own words, summarised; guard-checked
    report["quality"] = quality_check(final, edl, (out.w, out.h), extra=hold)
    done("check", passed=report["quality"]["passed"])
    report["seconds"] = round(time.monotonic() - t0, 1)
    (job / "report.json").write_text(json.dumps(report, indent=2))
    return report
