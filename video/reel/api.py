"""Reel API for the app (installed into the main API; off unless REELS_ENABLED=1).

POST   /v1/reels               start a reel: checks the file type/size and the "no client" tick, returns an upload URL
POST   /v1/reels/{id}/start    after the upload: queue it for editing
GET    /v1/reels/{id}          progress, then download links (short-lived)
GET    /v1/reels               my reels
DELETE /v1/reels/{id}          delete the reel and its files now

Payment (₹25 per reel) is added in Phase 6; until then the switch stays off in production.
"""

import re
import uuid

from .pipeline import MODES, STEPS
from .storage import MAX_UPLOAD_BYTES, VIDEO_TYPES

ACTIVE = ("awaiting_upload", "queued", "running")
MAX_ACTIVE = 3
END_CARDS = ("follow", "comment", "share", "save", "none")
LANGUAGES = ("en", "hi")
HANDLE = re.compile(r"^@?[A-Za-z0-9._]{1,30}$")
STEP_LABELS = {"inspect": "Checking your video", "transcribe": "Writing down every word",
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
            "quality_passed": q.get("passed")}
    if storage is not None and job["status"] == "done" and job.get("outputs"):
        names = {"reel_1080": "reel-1080p.mp4", "reel_720": "reel-720p.mp4", "cover": "cover.jpg"}
        out["downloads"] = {k: storage.download_url(v, names.get(k, k)) for k, v in job["outputs"].items()}
    return out


def install(app, jobs, storage, verified_clinician):
    from fastapi import Depends, HTTPException
    from pydantic import BaseModel, Field

    class ReelOptions(BaseModel):
        language: str | None = None
        end_card: str = "follow"
        handle: str | None = None

    class ReelIn(BaseModel):
        mode: str = "edited"
        content_type: str
        size_bytes: int = Field(gt=0)
        no_client_confirmed: bool = False
        options: ReelOptions = ReelOptions()

    @app.post("/v1/reels")
    def reel_create(body: ReelIn, c: dict = Depends(verified_clinician)):
        if not body.no_client_confirmed:
            raise HTTPException(422, "Please confirm that no client appears or is named in this video.")
        if body.mode not in MODES:
            raise HTTPException(422, "Unknown editing mode.")
        if body.content_type not in VIDEO_TYPES:
            raise HTTPException(415, "Please choose a video file (MP4, MOV or WebM).")
        if body.size_bytes > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "This video file is too large.")
        o = body.options
        if o.language not in (None, *LANGUAGES) or o.end_card not in END_CARDS or (
                o.handle and not HANDLE.match(o.handle)):
            raise HTTPException(422, "Please check the reel options.")
        if sum(j["status"] in ACTIVE for j in jobs.mine(c["id"])) >= MAX_ACTIVE:
            raise HTTPException(429, "You already have reels being made. Please wait for them to finish.")
        job = jobs.create(c["id"], body.mode, o.model_dump())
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
        if storage.size(job["source_key"]) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "This video file is too large.")
        jobs.queue(job_id, c["id"])
        return _view(jobs.get(job_id, c["id"]))

    @app.get("/v1/reels/{job_id}")
    def reel_get(job_id: uuid.UUID, c: dict = Depends(verified_clinician)):
        job = jobs.get(job_id, c["id"])
        if not job:
            raise HTTPException(404, "not found")
        return _view(job, storage)

    @app.get("/v1/reels")
    def reel_list(c: dict = Depends(verified_clinician)):
        return {"reels": [_view(j) for j in jobs.mine(c["id"])]}

    @app.delete("/v1/reels/{job_id}")
    def reel_delete(job_id: uuid.UUID, c: dict = Depends(verified_clinician)):
        job = jobs.delete(job_id, c["id"])
        if not job:
            raise HTTPException(404, "not found")
        storage.delete_prefix(job["source_key"].rsplit("/", 1)[0])
        return {"deleted": True}
