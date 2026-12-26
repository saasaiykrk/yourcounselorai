"""The reel worker: claims a queued job, edits it, stores the results, and cleans up expired files.
Run as its own Cloud Run service/job: python -m video.reel.worker. Logs carry job ids and step names only."""
from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
import time
import traceback
from pathlib import Path

from dataclasses import replace

from . import cover as cover_kit, editlist, pipeline
from .brain import preset_for
from .graphics import Brand
from .jobs import COVER_ERROR
from .media import LONG_SECONDS, MAX_SECONDS, MediaError, ToolError, extract_audio, probe, validate
from .transcribe import Word, hints_for, listen

LOG = logging.getLogger("reel.worker")
OUTPUTS = {"reel_1080": ("reel_1080.mp4", "video/mp4"), "reel_720": ("reel_720.mp4", "video/mp4"),
           "reel_1080_nomusic": ("reel_1080_nomusic.mp4", "video/mp4"),
           "cover": ("cover.jpg", "image/jpeg"), "cover_youtube": ("cover_youtube.jpg", "image/jpeg")}
VIDEOS = ("reel_1080", "reel_720", "reel_1080_nomusic")
UPLOAD_ERROR = "We couldn't read that picture. Please choose a JPEG or PNG photo."
GENERIC = "Something went wrong while editing. We'll try again; if it keeps failing, please upload again."


def process_one(jobs, storage, transcriber, work_root: str | Path | None = None, *, ai=None, guard=None,
                brand_for=None, settle=None, word_guard=None, more=None) -> str | None:
    """Edit one queued job. Returns its id, or None when the queue is empty.
    With options.review (the spelling check), the first pass only transcribes and waits for the counsellor;
    the second pass reuses that transcript with their corrections. `brand_for(clinician_id)` gives (Brand, end-card
    name); `ai` and `guard` go to the editor brain. `settle(job, delivered)` uses or gives back the held credit.
    `word_guard(text)`: with options.check_words (the counsellor's choice), the Ethics Guard's notes on the spoken
    words (spoken_check). A note never stops the reel; the counsellor decides.
    `more(job, credits)`: the file is longer than the length the credits were held for: hold that many more (False if
    there aren't enough: the job fails and every credit held for it is given back)."""
    job = jobs.claim()
    if not job:
        return None
    jid = str(job["id"])
    work = Path(tempfile.mkdtemp(prefix="reel-", dir=work_root))
    prefix = job["source_key"].rsplit("/", 1)[0]
    opts = job.get("options") or {}
    try:
        src = storage.get(job["source_key"], work / "source")
        _charge_length(job, src, more)
        transcript_key = f"{prefix}/transcript.json"
        if opts.get("review") and not opts.get("reviewed"):
            jobs.step(jid, "transcribe")
            m = probe(src)
            validate(m, _limit(opts))
            audio = extract_audio(src, work / "speech.wav")
            words = listen(transcriber, str(audio), opts.get("language"),
                           hints_for(opts.get("spellings"), opts.get("script"), opts.get("notes")))
            (work / "transcript.json").write_text(json.dumps([w.to_json() for w in words], ensure_ascii=False))
            storage.put(transcript_key, work / "transcript.json", "application/json")
            jobs.await_review(jid)
            LOG.info("reel %s waiting for the spelling check (%s words)", jid, len(words))
            return jid
        words = None
        if storage.exists(transcript_key):
            storage.get(transcript_key, work / "transcript.json")
            words = [Word(**w) for w in json.loads((work / "transcript.json").read_text())]
        brand, name = brand_for(job["clinician_id"]) if brand_for else (Brand(), "")
        ask = opts.get("end_card", "follow")
        end_card = None if ask == "none" else {"ask": ask, "handle": opts.get("handle") or brand.handle,
                                                 "name": name or brand.name}
        # The editor AI runs on the counsellor's own Gemini key on BYOK Scale (owner, 26 Dec 2026): tell it whose reel.
        job_ai = (lambda inputs: ai(inputs, cid=job["clinician_id"])) if getattr(ai, "per_counsellor", False) else ai
        report = pipeline.run(src, work / "job", transcriber, mode=job["mode"], language=opts.get("language"),
                              on_step=lambda s: jobs.step(jid, s), words=words, shape=opts.get("shape", "original"),
                              preset=opts.get("preset", "clean_expert"), intensity=opts.get("intensity", "dynamic"),
                              end_card=end_card, brand=brand, script=opts.get("script"),
                              spellings=opts.get("spellings"), corrections=opts.get("corrections"), ai=job_ai,
                              guard=guard, music=opts.get("music", "auto"),
                              music_level=opts.get("music_level", "medium"), max_seconds=_limit(opts),
                              framing=opts.get("framing", "auto"), layout=opts.get("layout", "auto"),
                              style=opts.get("caption_style") or None, caption_words=opts.get("caption_words", "all"),
                              caption_place=opts.get("caption_place", "auto"),
                              custom_colours=bool(opts.get("custom_colours")), notes=opts.get("notes") or "",
                              studio_voice=opts.get("studio_voice", True), edit_list=opts.get("edit_list"),
                              allowed_numbers=_crisis_numbers() if opts.get("edit_list") else None)
        if opts.get("edit_list") and word_guard is not None:     # their own on-screen words: tips, never a block
            report["edit_list_check"] = word_guard(" ".join(r.what for r in editlist.parse(opts["edit_list"])
                                                            if r.kind == "TEXT"))
        if opts.get("check_words") and word_guard is not None:
            said = json.loads((work / "job" / "transcript.json").read_text())       # with their corrections
            report["word_check"] = word_guard(" ".join(w["text"] for w in said if w.get("text")))
        outputs = {}
        for name_, (fname, ctype) in OUTPUTS.items():
            if not (work / "job" / fname).exists():          # e.g. no music-free copy when there is no music
                continue
            key = f"{prefix}/{fname}"
            storage.put(key, work / "job" / fname, ctype)
            outputs[name_] = key
        for thumb in sorted((work / "job").glob("cand_*.jpg")):     # the moments to pick a cover from
            key = f"{prefix}/{thumb.name}"
            storage.put(key, thumb, "image/jpeg")
            outputs[thumb.stem] = key
        for extra in ("edl.json", "transcript.json", "plan.json"):
            storage.put(f"{prefix}/{extra}", work / "job" / extra, "application/json")
        jobs.finish(jid, report, outputs)
        if settle:
            settle(job, True)
        LOG.info("reel %s done in %ss, quality passed=%s", jid, report.get("seconds"),
                 report.get("quality", {}).get("passed"))
    except MediaError as e:            # the video itself is unusable: tell the counsellor, don't retry
        if jobs.fail(jid, str(e), retry=False) == "failed" and settle:
            settle(job, False)
        LOG.info("reel %s rejected: %s", jid, type(e).__name__)
    except Exception as e:             # our side: retry (up to jobs.MAX_ATTEMPTS)
        if jobs.fail(jid, GENERIC, retry=True) == "failed" and settle:
            settle(job, False)
        LOG.warning("reel %s failed at attempt %s, step %s: %s at %s", jid, job.get("attempts"),
                    (jobs.get(jid) or {}).get("step"), type(e).__name__, _where(e))
        if isinstance(e, ToolError):   # FFmpeg's own error lines: tool output (filters, codecs), never words said
            LOG.warning("reel %s %s: %s; %s", jid, e.tool, e.last, _shape(work / "source"))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return jid


def process_cover(jobs, storage, work_root: str | Path | None = None, *, brand_for=None) -> str | None:
    """Make a requested cover for a finished reel (jobs.request_cover). The reel stays "done" throughout and is
    never billed again. The picture: the counsellor's upload, a moment they picked, or the best moment. With
    first_frame the reel's first half second shows the cover; the untouched reels are kept as plain_*.mp4 so the
    cover can be changed or taken off again."""
    job = jobs.claim_cover()
    if not job:
        return None
    jid = str(job["id"])
    opts = job.get("options") or {}
    req = opts["cover_request"]
    info = (job.get("report") or {}).get("cover") or {}
    prefix = job["source_key"].rsplit("/", 1)[0]
    work = Path(tempfile.mkdtemp(prefix="cover-", dir=work_root))
    upload = bool(req.get("upload"))
    try:
        _, vibe = preset_for(opts.get("preset", "clean_expert"))
        brand = brand_for(job["clinician_id"])[0] if brand_for else Brand()
        if opts.get("custom_colours") and brand_for:
            vibe = replace(vibe, primary=brand.primary, accent=brand.accent)
        frame = None
        if upload:
            pic = storage.get(f"{prefix}/cover_upload", work / "upload")
        else:
            cands = info.get("candidates") or []
            frame = req.get("frame")
            if not isinstance(frame, int) or not 0 <= frame < len(cands):
                frame = info.get("best", 0) if cands else None
            src = storage.get(job["source_key"], work / "source")
            pic = cover_kit.grab(src, cands[frame]["src"] if frame is not None else 0.5, work / "pic.jpg")
        try:
            made = cover_kit.make(pic, req.get("headline") or "", vibe, work, opts.get("handle") or brand.handle)
        except ValueError:
            if upload:
                jobs.cover_failed(jid, req["rid"], UPLOAD_ERROR)
                LOG.info("reel %s cover upload unreadable", jid)
                return jid
            raise
        outputs = {}
        for name, path in made.items():
            key = f"{prefix}/{path.name}"
            storage.put(key, path, "image/jpeg")
            outputs[name] = key
        _first_frame(storage, job, prefix, made, work, bool(req.get("first_frame")))
        ok = jobs.cover_done(jid, req["rid"], outputs, {
            "headline": cover_kit.short(req.get("headline") or ""),
            "source": "upload" if upload else ("design" if req.get("headline") else "frame"), "frame": frame,
            "first_frame": bool(req.get("first_frame")), "version": int(info.get("version", 1)) + 1})
        if not ok:                     # saved or deleted meanwhile: leave no files behind
            storage.delete_prefix(prefix)
        LOG.info("reel %s cover made (%s)", jid, "upload" if upload else "frame")
    except Exception as e:
        jobs.cover_failed(jid, req["rid"], COVER_ERROR)
        LOG.warning("reel %s cover failed: %s at %s", jid, type(e).__name__, _where(e))
        if isinstance(e, ToolError):
            LOG.warning("reel %s %s: %s", jid, e.tool, e.last)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return jid


def _first_frame(storage, job, prefix: str, made: dict, work: Path, on: bool) -> None:
    for name in VIDEOS:
        key = (job.get("outputs") or {}).get(name)
        if not key:
            continue
        plain_key = f"{prefix}/plain_{key.rsplit('/', 1)[-1]}"
        if storage.exists(plain_key):
            plain = storage.get(plain_key, work / f"plain_{name}.mp4")
        elif on:                       # first time: keep the untouched reel
            plain = storage.get(key, work / f"plain_{name}.mp4")
            storage.put(plain_key, plain, "video/mp4")
        else:
            continue                   # never had a cover frame: nothing to change
        out = (cover_kit.first_frame(plain, made["cover"], made["cover_youtube"], work / f"ff_{name}.mp4",
                                     crf=23 if name == "reel_720" else 18) if on else plain)
        storage.put(key, out, "video/mp4")


def _crisis_numbers() -> set[str]:
    """The only numbers a helpline card may show (CLAUDE.md rule 8); none if the register can't be read."""
    try:
        from app.growth.crisis import all_numbers
        return all_numbers()
    except Exception:                  # no register: the card shows no number at all
        return set()


def spoken_check(text: str) -> list[dict]:
    """The Ethics Guard on the counsellor's own spoken words (their choice): {message, fix, phrase} per note.
    The phrase is what they said; it is left out for identifiers, whose values are never returned (rule 5)."""
    from app.growth import guard as ethics
    r = ethics.check("caption", {"spoken": text})
    return [{"message": f.message, "fix": f.fix, "phrase": None if f.rule.startswith("1.") else f.match}
            for f in [*r.blocks, *r.warnings]]


def _where(e: BaseException) -> str:
    """Where it broke, as file:line for the last frames (newest last). Never the message: it can hold words."""
    frames = traceback.extract_tb(e.__traceback__)[-3:]
    return " < ".join(f"{Path(f.filename).name}:{f.lineno}" for f in reversed(frames))


def _shape(src: Path) -> str:
    """The video's size, rotation and frame rate (no content), so a failure can be rebuilt with a test file."""
    try:
        m = probe(src)
        return f"source {m.width}x{m.height} rot {m.rotation} {m.fps:.2f}fps {m.duration:.0f}s"
    except Exception:
        return "source unreadable"


def clean_expired(jobs, storage) -> int:
    n = 0
    for job in jobs.expired():
        storage.delete_prefix(job["source_key"].rsplit("/", 1)[0])
        jobs.mark_expired(job["id"])
        n += 1
    return n


def _charge_length(job: dict, src, more) -> None:
    """Credits were held for the length the phone read (2 a minute): a longer file needs the difference."""
    opts = job.get("options") or {}
    if opts.get("funding") != "credit" or more is None:
        return
    from app.billing import video_credits
    m = probe(src)
    validate(m, _limit(opts))
    need = video_credits(m.duration) - int(opts.get("credits") or video_credits(60))
    if need > 0 and not more(job, need):
        mins, secs = divmod(int(round(m.duration)), 60)
        raise MediaError(f"This video is {mins}:{secs:02d} long and needs {video_credits(m.duration)} credits, more "
                         "than you have. Your credits are back: buy credits, then make it again.")


def _production_hooks():                # pragma: no cover - needs the real app config
    """Brand Kit, the admin's AI model (Gemini) and the Ethics Guard from the main app. If the AI cannot be set
    up, the free rule-based editor is used."""
    from app import db
    from app.growth import guard as ethics
    from app.growth.store import DbStore
    growth = DbStore(db._conn)

    def brand_for(cid):
        kit = growth.get_kit(cid).get("kit", {}) or {}
        b = Brand(primary=(kit.get("colour_primary") or "#2E2A6B").lstrip("#"),
                  accent=(kit.get("colour_accent") or "#FFD84D").lstrip("#"),
                  name=kit.get("display_name", ""), handle=kit.get("instagram_handle", ""))
        return b, kit.get("display_name", "")

    def guard(fields):
        return not ethics.check("caption", fields).block

    ai = None
    try:
        from app.main import GROWTH_AI

        def ai(inputs, cid=None):            # cid: their own Gemini key on BYOK Scale, never ours instead
            return GROWTH_AI.generate("reel-editor", inputs, "reel-plan", brand={}, cid=cid)
        ai.per_counsellor = True
    except Exception as e:
        LOG.warning("AI editor unavailable, using the rule-based editor: %s", type(e).__name__)
    from app import billing_db

    def settle(job, delivered):
        if (job.get("options") or {}).get("funding") == "daily":     # a job started before the credits wallet
            if not delivered:
                billing_db.reel_daily_give_back(job["clinician_id"], str(job["id"]))
            return
        if (job.get("options") or {}).get("funding") == "credit":
            for key in (str(job["id"]), str(job["id"]) + ":more"):     # ":more": a longer file than the phone read
                (billing_db.consume(job["clinician_id"], key) if delivered
                 else billing_db.release(job["clinician_id"], key, "reel not delivered"))

    def more(job, credits):
        try:
            billing_db.reserve(job["clinician_id"], "growth", str(job["id"]) + ":more", credits,
                               "AI video edit (longer video)")
            return True
        except (billing_db.AlreadyCharged, billing_db.InProgress):
            return True
        except billing_db.NoCredit:
            return False

    return brand_for, guard, ai, settle, more


def _limit(opts: dict) -> float:
    """The longest video this job may be: set by the server when it was created (10 minutes, 15 for admins)."""
    try:
        return min(LONG_SECONDS, float(opts.get("max_seconds") or MAX_SECONDS))
    except (TypeError, ValueError):
        return MAX_SECONDS


def main() -> None:                    # pragma: no cover - deployment entry point
    logging.basicConfig(level=logging.INFO)
    from app import db
    from .jobs import DbJobs
    from .storage import GcsStorage
    from .transcribe import FasterWhisper
    jobs, storage = DbJobs(db._conn), GcsStorage(os.environ["REEL_BUCKET"])
    transcriber = FasterWhisper(os.environ.get("REEL_WHISPER_MODEL", "small"))
    brand_for, guard, ai, settle, more = _production_hooks()
    idle_since, last_clean = time.monotonic(), 0.0
    while True:
        if time.monotonic() - last_clean > 3600:
            clean_expired(jobs, storage)
            last_clean = time.monotonic()
        if process_one(jobs, storage, transcriber, ai=ai, guard=guard, brand_for=brand_for, settle=settle,
                       word_guard=spoken_check, more=more) or process_cover(jobs, storage, brand_for=brand_for):
            idle_since = time.monotonic()
        elif (time.monotonic() - idle_since > float(os.environ.get("REEL_IDLE_EXIT", "60"))
              and not jobs.reviews_waiting()):
            return                     # a Cloud Run job: exit when nothing is queued and no spelling check is open
        else:
            time.sleep(3)


if __name__ == "__main__":
    main()
