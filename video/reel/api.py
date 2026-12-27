"""Reel API for the app (installed into the main API; off unless REELS_ENABLED=1).

POST   /v1/reels               start a reel: checks the file type/size and the "no client" tick, returns an upload URL
POST   /v1/reels/{id}/start    after the upload: queue it for editing
GET    /v1/reels/{id}          progress, then download links (short-lived)
GET    /v1/reels/{id}/transcript   the spelling check: what we heard, line by line
POST   /v1/reels/{id}/transcript   corrections → editing continues (or by itself after 10 minutes)
POST   /v1/reels/{id}/cover    a new cover: a moment, the counsellor's own picture, a headline (Ethics Guard checked)
POST   /v1/reels/{id}/cover/upload   an upload URL for their own cover picture
POST   /v1/reels/{id}/done     the counsellor saved their reel: delete the files now (else after 24 hours)
GET    /v1/reels               my reels
DELETE /v1/reels/{id}          delete the reel and its files now

Payment (owner, 26 Dec 2026): 2 credits a minute of the uploaded video (app/billing.py video_credits), held at Start
from the length the phone read, and topped up by the worker if the file is longer. Admins edit for free. A reel can
have up to MAX_COVERS new covers.
"""

import re
import uuid
from datetime import datetime, timedelta, timezone

from .brain import INTENSITIES, PRESETS
from .align import line_corrections, transcript_lines
from .captions import STYLES as CAPTION_STYLES
from .vibes import VIBES
from .layout import CAPTION_PLACES, FRAMINGS, SHAPES
from .pipeline import MODES, STEPS
from .cover import MAX_HEADLINE, MAX_WORDS
from .editlist import MAX_CHARS as MAX_LIST_CHARS, EditListError, parse as parse_list
from .media import LONG_SECONDS, MAX_SECONDS
from app.billing import video_credits
from .storage import MAX_LONG_UPLOAD_BYTES, MAX_UPLOAD_BYTES, VIDEO_TYPES
from .transcribe import Word
from app.growth.languages import ALL as _LANGS

IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp")
MAX_COVER_BYTES = 10 * 1024 * 1024
ACTIVE = ("awaiting_upload", "queued", "running", "awaiting_review")
MAX_ACTIVE = 3
MAX_COVERS = 5                                 # new covers a counsellor can make for one reel (owner, 26 Dec 2026)
END_CARDS = ("follow", "comment", "share", "save", "none")
LANGUAGES = tuple(_LANGS)                      # 16 languages (app/growth/languages.py)
LAYOUTS = ("auto", "stage", "full")
COLOUR = re.compile(r"^#?[0-9A-Fa-f]{6}$")
from .finishing import MUSIC_LEVELS, library as _library  # noqa: E402  (tracks and volumes a counsellor can choose)
MUSIC_CHOICES = ("auto", "off", "calm", "uplifting", "focus", *(t["id"] for t in _library()))
HANDLE = re.compile(r"^@?[A-Za-z0-9._]{1,30}$")
STEP_LABELS = {"review": "Your spelling check", "inspect": "Checking your video", "transcribe": "Writing down every word",
               "plan": "Trimming pauses and retakes", "render": "Making your reel in full HD",
               "check": "Checking sound and picture", "ready": "Your reel is ready"}


def _view(job: dict, storage=None) -> dict:
    out = {"id": str(job["id"]), "status": job["status"], "mode": job["mode"], "step": job.get("step"),
           "step_label": STEP_LABELS.get(job.get("step") or "", None), "steps": [STEP_LABELS[s] for s in STEPS],
           "error": job.get("error"), "created_at": job["created_at"].isoformat(),
           "expires_at": job["expires_at"].isoformat()}
    rep = job.get("report") or {}
    if rep:
        q = rep.get("quality") or {}
        out["result"] = {"duration": q.get("duration"), "source_duration": rep.get("steps", {}).get(
            "inspect", {}).get("duration"), "to_review": rep.get("steps", {}).get("plan", {}).get("to_review", 0),
            "quality_passed": q.get("passed"), "post_caption": rep.get("post_caption", ""),
            "warnings": rep.get("steps", {}).get("inspect", {}).get("warning_text", []),
            "word_check": rep.get("word_check"),     # None: not chosen; []: checked, nothing found
            "output": rep.get("steps", {}).get("inspect", {}).get("output_size"), "cover": _cover_view(job),
            "edit_list": rep.get("edit_list"), "edit_list_check": rep.get("edit_list_check")}
    if storage is not None and job["status"] == "done" and job.get("outputs"):
        names = {"reel_1080": "reel-1080p.mp4", "reel_720": "reel-720p.mp4", "cover": "cover-instagram.jpg",
                 "cover_youtube": "cover-youtube.jpg", "reel_1080_nomusic": "reel-1080p-no-music.mp4"}
        out["downloads"] = {k: storage.download_url(v, names.get(k, f"{k}.jpg" if k.startswith("cand_") else k))
                            for k, v in job["outputs"].items()}
    return out


def _cover_view(job: dict) -> dict | None:
    """The cover: headline, where its picture came from, the moments to choose from, and whether a new one is being
    made. None for reels made before covers could be chosen."""
    rep = job.get("report") or {}
    c = rep.get("cover")
    if not c:
        return None
    return {"headline": c.get("headline", ""), "source": c.get("source"), "frame": c.get("frame"),
            "first_frame": bool(c.get("first_frame")), "version": c.get("version", 1),
            "moments": [round(m.get("at", 0), 1) for m in c.get("candidates") or []],
            "pending": bool((job.get("options") or {}).get("cover_request")), "error": rep.get("cover_error"),
            "made": int((job.get("options") or {}).get("covers") or 0)}


def headline_problem(text: str) -> str | None:
    """The Ethics Guard on a cover headline: the first block's message and fix, or None. Never echoes the text."""
    if not text:
        return None
    from app.growth import guard as ethics
    r = ethics.check("caption", {"on_screen": text})
    return f"{r.blocks[0].message} {r.blocks[0].fix}".strip() if r.block else None


def _in_progress(job: dict) -> bool:
    """Counts toward the limit. A reel whose video never arrived stops counting after 30 minutes."""
    if job["status"] == "awaiting_upload":
        return datetime.now(timezone.utc) - job["created_at"] < timedelta(minutes=30)
    return job["status"] in ACTIVE


def install(app, jobs, storage, verified_clinician, billing=None, wake=None, admins_only: bool = False, gate=None,
            max_workers: int = 3):
    """`billing`: app.billing_api's service (reel_status / reel_authorize / reel_settle); None = free (tests).
    `wake()`: start the worker (wake.py) when a reel is queued. `admins_only`: a live test before opening it to
    everyone (others get 404, so the app hides AI Reel Studio). `gate(c, seconds)`: the AI safety gate
    (app/ai_gate_api.video_check: switch, pauses, video minutes, a counsellor stopped after failures), raises the
    HTTP error before any credit is held. `max_workers`: no new worker starts while this many videos are being
    edited; a running worker takes the next one (a cap on what a flood of videos can cost)."""
    from fastapi import Depends, HTTPException
    from pydantic import BaseModel, Field

    raw_clinician = verified_clinician

    def verified_clinician(c: dict = Depends(raw_clinician)) -> dict:       # noqa: F811 - the gated version
        if admins_only and not c.get("is_admin"):
            raise HTTPException(404, "not found")
        return c

    class ReelOptions(BaseModel):
        language: str | None = None
        end_card: str = "follow"
        handle: str | None = None
        shape: str = "original"                      # keep the recording's shape unless asked
        preset: str = "clean_explainer"             # a vibe (vibes.py) or one of the first six style names
        caption_style: str | None = None             # None: the vibe's own caption style
        caption_words: str = "all"                   # all (every word) | key (key words only: topic, "success")
        caption_place: str = "auto"                  # auto (clear of the face) | bottom | middle | top
        layout: str = "auto"                         # auto (the vibe's) | stage | full
        custom_colours: bool = False                 # the Brand Kit's colours instead of the vibe's
        studio_voice: bool = True                    # clean up and polish the voice
        check_words: bool = False                    # the counsellor's choice: Ethics Guard reads their spoken words
        notes: str | None = Field(default=None, max_length=500)   # notes for the editor
        intensity: str = "dynamic"
        review: bool = True                          # the spelling check before editing
        framing: str = "auto"            # auto | zoom ("zoom in on me") | fit (whole picture)
        music: str = "auto"              # auto (from the style) | off (they add music on Instagram) | a mood | a track
        music_level: str = "medium"      # low | medium | high: how loud the music sits under the voice
        script: str | None = Field(default=None, max_length=6000)
        spellings: list[str] = Field(default_factory=list, max_length=20)
        edit_list: str | None = Field(default=None, max_length=MAX_LIST_CHARS)   # their own shot list (editlist.py)

    class CoverIn(BaseModel):
        frame: int | None = Field(default=None, ge=0, le=50)   # one of the moments; None: the best one
        upload: bool = False                                   # their own picture (uploaded first)
        no_client_confirmed: bool = False                      # needed with an upload
        headline: str = Field(default="", max_length=MAX_HEADLINE)
        first_frame: bool = False                              # show the cover in the reel's first half second

    class CoverUploadIn(BaseModel):
        content_type: str
        size_bytes: int = Field(gt=0)

    class TranscriptFix(BaseModel):
        corrections: dict[str, str] = Field(default_factory=dict, max_length=300)   # {word index: text}
        lines: dict[str, str] = Field(default_factory=dict, max_length=200)          # {"from-to": sentence}

    class ReelIn(BaseModel):
        mode: str = "edited"
        content_type: str
        size_bytes: int = Field(gt=0)
        no_client_confirmed: bool = False
        seconds: float | None = Field(default=None, ge=0, le=3600)   # the length the phone read (None: not known)
        options: ReelOptions = ReelOptions()

    @app.post("/v1/reels")
    def reel_create(body: ReelIn, c: dict = Depends(verified_clinician)):
        if not body.no_client_confirmed:
            raise HTTPException(422, "Please confirm that no client appears or is named in this video.")
        if body.mode not in MODES:
            raise HTTPException(422, "Unknown editing mode.")
        if body.content_type not in VIDEO_TYPES:
            raise HTTPException(415, "Please choose a video file (MP4, MOV or WebM).")
        o = body.options
        admin = bool(c.get("is_admin"))           # owner: counsellors up to 10 minutes, admins 15
        if body.size_bytes > (MAX_LONG_UPLOAD_BYTES if admin else MAX_UPLOAD_BYTES):
            raise HTTPException(413, "This video file is too large.")
        limit = LONG_SECONDS if admin else MAX_SECONDS
        if body.seconds is not None and body.seconds > limit + 0.5:
            raise HTTPException(422, f"Videos can be up to {int(limit // 60)} minutes long. Trim it in your phone's "
                                     "gallery, then choose it again.")
        if o.edit_list:
            try:
                o.edit_list = "\n".join(f"{r.spoken}|{r.kind}|{r.what}|{r.search}|{r.backup}|{r.seconds:g}"
                                         for r in parse_list(o.edit_list))
                from app.growth.core import clean_input
                clean_input(o.edit_list)
            except EditListError as e:
                raise HTTPException(422, str(e))
            except Exception as e:                       # client details: refused, values never returned
                if type(e).__name__ == "IdentifiersInInput":
                    raise HTTPException(422, {"error": "identifiers_detected", "message":
                                              "Your edit list looks like it has client details. Remove them."})
                raise
        if o.language not in (None, *LANGUAGES) or o.end_card not in END_CARDS or (
                o.handle and not HANDLE.match(o.handle)) or o.shape not in ("original", *SHAPES) or (
                o.preset not in PRESETS and o.preset not in VIBES) or (
                o.caption_style and o.caption_style not in CAPTION_STYLES) or o.caption_words not in ("all", "key") or o.caption_place not in CAPTION_PLACES or o.layout not in LAYOUTS or o.intensity not in INTENSITIES or o.music not in MUSIC_CHOICES or o.music_level not in MUSIC_LEVELS or o.framing not in FRAMINGS or any(
                len(x) > 40 for x in o.spellings):
            raise HTTPException(422, "Please check the reel options.")
        if sum(_in_progress(j) for j in jobs.mine(c["id"])) >= MAX_ACTIVE:
            raise HTTPException(429, "You already have reels being made. Please wait for them to finish.")
        job = jobs.create(c["id"], body.mode, {**o.model_dump(), "max_seconds": limit, "seconds": body.seconds})
        return {**_view(job), "upload": {"method": "PUT", "url": storage.upload_url(job["source_key"],
                                                                                    body.content_type),
                                         "headers": {"Content-Type": body.content_type}}}

    @app.post("/v1/reels/{job_id}/start")
    def reel_start(job_id: uuid.UUID, c: dict = Depends(verified_clinician)):
        job = jobs.get(job_id, c["id"])
        if not job:
            raise HTTPException(404, "not found")
        if job["status"] != "awaiting_upload":
            return _view(job)
        if not storage.exists(job["source_key"]):
            raise HTTPException(409, "The video hasn't finished uploading yet.")
        long = float((job.get("options") or {}).get("max_seconds") or MAX_SECONDS) > MAX_SECONDS
        if storage.size(job["source_key"]) > (MAX_LONG_UPLOAD_BYTES if long else MAX_UPLOAD_BYTES):
            raise HTTPException(413, "This video file is too large.")
        credits = video_credits((job.get("options") or {}).get("seconds") or 60)
        if gate:
            gate(c, float((job.get("options") or {}).get("seconds") or 60))
        if billing and not c.get("is_admin"):     # 402 with what is on sale when there aren't enough credits
            funding = billing.reel_authorize(c, str(job_id), credits)
        else:
            funding = "free"
        jobs.queue(job_id, c["id"], {"funding": funding, "credits": credits})
        if wake and jobs.running() < max_workers:
            wake()
        return _view(jobs.get(job_id, c["id"]))

    @app.get("/v1/reels/credits")
    def reel_credits(c: dict = Depends(verified_clinician)):
        status = billing.reel_status(c) if billing else {"pricing": False, "credits": 0, "offer": None}
        if c.get("is_admin"):
            status = {**status, "pricing": False}           # admins edit for free
        return {**status, "max_seconds": LONG_SECONDS if c.get("is_admin") else MAX_SECONDS,
                "max_bytes": MAX_LONG_UPLOAD_BYTES if c.get("is_admin") else MAX_UPLOAD_BYTES,
                "max_covers": MAX_COVERS}

    def _give_back(job):
        if billing and job["status"] not in ("done", "failed", "expired"):
            billing.reel_settle(job["clinician_id"], str(job["id"]), (job.get("options") or {}).get("funding", ""),
                                False)

    @app.get("/v1/reels/{job_id}")
    def reel_get(job_id: uuid.UUID, c: dict = Depends(verified_clinician)):
        job = jobs.get(job_id, c["id"])
        if not job:
            raise HTTPException(404, "not found")
        return _view(job, storage)

    @app.get("/v1/reels/{job_id}/transcript")
    def reel_transcript(job_id: uuid.UUID, c: dict = Depends(verified_clinician)):
        job = jobs.get(job_id, c["id"])
        if not job:
            raise HTTPException(404, "not found")
        key = job["source_key"].rsplit("/", 1)[0] + "/transcript.json"
        if job["status"] not in ("awaiting_review", "done") or not storage.exists(key):
            raise HTTPException(409, "The words are not ready yet.")
        import json
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            words = json.loads(storage.get(key, Path(d) / "t.json").read_text())
        objs = [Word(**w) for w in words]
        return {"status": job["status"], "words": [{"i": i, "text": w["text"], "start": w["start"]}
                                                   for i, w in enumerate(words)], "lines": transcript_lines(objs)}

    @app.post("/v1/reels/{job_id}/transcript")
    def reel_transcript_fix(job_id: uuid.UUID, body: TranscriptFix, c: dict = Depends(verified_clinician)):
        clean = {k: v.strip() for k, v in body.corrections.items()  # typed fixes; blanks are ignored
                 if k.isdigit() and isinstance(v, str) and 0 < len(v.strip()) <= 40}
        if body.lines:                          # whole sentences edited: turn them into word fixes (timing kept)
            job = jobs.get(job_id, c["id"])
            key = job["source_key"].rsplit("/", 1)[0] + "/transcript.json" if job else ""
            if not job or not storage.exists(key):
                raise HTTPException(409, "This reel is not waiting for a spelling check.")
            import json
            import tempfile
            from pathlib import Path
            with tempfile.TemporaryDirectory() as d:
                words = [Word(**w) for w in json.loads(storage.get(key, Path(d) / "t.json").read_text())]
            for span, text in body.lines.items():
                a, _, b = span.partition("-")
                if not (a.isdigit() and b.isdigit()) or not isinstance(text, str) or len(text) > 400:
                    raise HTTPException(422, "Please check the corrected lines.")
                a, b = int(a), int(b)
                if 0 <= a <= b < len(words) and b - a < 40 and text.strip():
                    clean.update(line_corrections(words, a, b, text.strip()))
        if not jobs.approve(job_id, c["id"], clean):
            raise HTTPException(409, "This reel is not waiting for a spelling check.")
        if wake:
            wake()
        return _view(jobs.get(job_id, c["id"]))

    def _done_job(job_id, c):
        job = jobs.get(job_id, c["id"])
        if not job:
            raise HTTPException(404, "not found")
        if job["status"] != "done":
            raise HTTPException(409, "The cover can be changed once the reel is ready.")
        return job

    @app.post("/v1/reels/{job_id}/cover/upload")
    def reel_cover_upload(job_id: uuid.UUID, body: CoverUploadIn, c: dict = Depends(verified_clinician)):
        job = _done_job(job_id, c)
        if body.content_type not in IMAGE_TYPES:
            raise HTTPException(415, "Please choose a photo (JPEG, PNG or WebP).")
        if body.size_bytes > MAX_COVER_BYTES:
            raise HTTPException(413, "This picture is too large (10 MB at most).")
        key = job["source_key"].rsplit("/", 1)[0] + "/cover_upload"
        return {"upload": {"method": "PUT", "url": storage.upload_url(key, body.content_type),
                           "headers": {"Content-Type": body.content_type}}}

    @app.post("/v1/reels/{job_id}/cover")
    def reel_cover(job_id: uuid.UUID, body: CoverIn, c: dict = Depends(verified_clinician)):
        job = _done_job(job_id, c)
        if not c.get("is_admin") and int((job.get("options") or {}).get("covers") or 0) >= MAX_COVERS:
            raise HTTPException(429, {"error": "cover_limit", "message": f"That's {MAX_COVERS} new covers for this "
                                      "reel, the most it can have. Choose one of the covers you made."})
        headline = " ".join(body.headline.split())
        if len(headline.split()) > MAX_WORDS:
            raise HTTPException(422, {"error": "cover_headline", "message": f"Please keep the headline to {MAX_WORDS} "
                                      "words or fewer (4 or 5 read best at thumbnail size)."})
        problem = headline_problem(headline)
        if problem:                    # {"error", "message"}: the app shows the message as it is
            raise HTTPException(422, {"error": "cover_headline", "message": problem})
        if body.upload:
            if not body.no_client_confirmed:
                raise HTTPException(422, "Please confirm that no client appears in this picture.")
            key = job["source_key"].rsplit("/", 1)[0] + "/cover_upload"
            if not storage.exists(key):
                raise HTTPException(409, "The picture hasn't finished uploading yet.")
            if storage.size(key) > MAX_COVER_BYTES:
                raise HTTPException(413, "This picture is too large (10 MB at most).")
        if not jobs.request_cover(job_id, c["id"], {"frame": body.frame, "upload": body.upload,
                                                      "headline": headline, "first_frame": body.first_frame}):
            raise HTTPException(409, "The cover can be changed once the reel is ready.")
        if wake:
            wake()
        return _view(jobs.get(job_id, c["id"]), storage)

    @app.post("/v1/reels/{job_id}/done")
    def reel_done(job_id: uuid.UUID, c: dict = Depends(verified_clinician)):
        job = jobs.get(job_id, c["id"])
        if not job:
            raise HTTPException(404, "not found")
        _give_back(job)
        storage.delete_prefix(job["source_key"].rsplit("/", 1)[0])
        jobs.mark_expired(job["id"])
        return {"deleted_files": True}

    @app.get("/v1/reels")
    def reel_list(c: dict = Depends(verified_clinician)):
        return {"reels": [_view(j) for j in jobs.mine(c["id"])]}

    @app.delete("/v1/reels/{job_id}")
    def reel_delete(job_id: uuid.UUID, c: dict = Depends(verified_clinician)):
        job = jobs.delete(job_id, c["id"])
        if not job:
            raise HTTPException(404, "not found")
        _give_back(job)
        storage.delete_prefix(job["source_key"].rsplit("/", 1)[0])
        return {"deleted": True}
