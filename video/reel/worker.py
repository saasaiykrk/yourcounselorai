"""The reel worker: claims a queued job, edits it, stores the results, and cleans up expired files.
Run as its own Cloud Run service/job: python -m video.reel.worker. Logs carry job ids and step names only."""
from __future__ import annotations

import logging
import os
import shutil
import tempfile
import time
from pathlib import Path

from . import pipeline
from .media import MediaError

LOG = logging.getLogger("reel.worker")
OUTPUTS = {"reel_1080": ("reel_1080.mp4", "video/mp4"), "reel_720": ("reel_720.mp4", "video/mp4"),
           "cover": ("cover.jpg", "image/jpeg")}
GENERIC = "Something went wrong while editing. We'll try again; if it keeps failing, please upload again."


def process_one(jobs, storage, transcriber, work_root: str | Path | None = None) -> str | None:
    """Edit one queued job. Returns its id, or None when the queue is empty."""
    job = jobs.claim()
    if not job:
        return None
    jid = str(job["id"])
    work = Path(tempfile.mkdtemp(prefix="reel-", dir=work_root))
    try:
        src = storage.get(job["source_key"], work / "source")
        opts = job.get("options") or {}
        report = pipeline.run(src, work / "job", transcriber, mode=job["mode"], language=opts.get("language"),
                              on_step=lambda s: jobs.step(jid, s))
        prefix = job["source_key"].rsplit("/", 1)[0]
        outputs = {}
        for name, (fname, ctype) in OUTPUTS.items():
            key = f"{prefix}/{fname}"
            storage.put(key, work / "job" / fname, ctype)
            outputs[name] = key
        for extra in ("edl.json", "transcript.json"):
            storage.put(f"{prefix}/{extra}", work / "job" / extra, "application/json")
        jobs.finish(jid, report, outputs)
        LOG.info("reel %s done in %ss, quality passed=%s", jid, report.get("seconds"),
                 report.get("quality", {}).get("passed"))
    except MediaError as e:            # the video itself is unusable: tell the counsellor, don't retry
        jobs.fail(jid, str(e), retry=False)
        LOG.info("reel %s rejected: %s", jid, type(e).__name__)
    except Exception as e:             # our side: retry (up to jobs.MAX_ATTEMPTS)
        jobs.fail(jid, GENERIC, retry=True)
        LOG.warning("reel %s failed at attempt %s: %s", jid, job.get("attempts"), type(e).__name__)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return jid


def clean_expired(jobs, storage) -> int:
    n = 0
    for job in jobs.expired():
        storage.delete_prefix(job["source_key"].rsplit("/", 1)[0])
        jobs.mark_expired(job["id"])
        n += 1
    return n


def main() -> None:                    # pragma: no cover - deployment entry point
    logging.basicConfig(level=logging.INFO)
    from app import db
    from .jobs import DbJobs
    from .storage import GcsStorage
    from .transcribe import FasterWhisper
    jobs, storage = DbJobs(db._conn), GcsStorage(os.environ["REEL_BUCKET"])
    transcriber = FasterWhisper(os.environ.get("REEL_WHISPER_MODEL", "small"))
    idle_since, last_clean = time.monotonic(), 0.0
    while True:
        if time.monotonic() - last_clean > 3600:
            clean_expired(jobs, storage)
            last_clean = time.monotonic()
        if process_one(jobs, storage, transcriber):
            idle_since = time.monotonic()
        elif time.monotonic() - idle_since > float(os.environ.get("REEL_IDLE_EXIT", "600")):
            return                     # as a Cloud Run job: exit when the queue has been empty a while
        else:
            time.sleep(3)


if __name__ == "__main__":
    main()
