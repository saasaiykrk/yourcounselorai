"""Start the reel worker only when there is work (pay per use): the API asks Cloud Run to run the worker job
(REEL_WORKER_JOB = projects/<p>/locations/<r>/jobs/<name>) with the service's own identity; no key exists.
Fire-and-forget on a thread; if it fails, the next Start or the hourly schedule picks the reel up."""
from __future__ import annotations

import logging
import os
import threading

LOG = logging.getLogger("reel.wake")


def make_waker(job: str | None = None, post=None):
    job = job or os.environ.get("REEL_WORKER_JOB", "")
    if not job:
        return None

    def _run():
        try:
            if post is not None:
                post(job)
                return
            import httpx

            from app.gemini_client import ServiceIdentityAuth
            r = httpx.post(f"https://run.googleapis.com/v2/{job}:run", auth=ServiceIdentityAuth(), timeout=15)
            if r.status_code >= 300:
                LOG.warning("reel worker start refused: %s", r.status_code)
        except Exception as e:                  # never breaks the request that queued the reel
            LOG.warning("reel worker start failed: %s", type(e).__name__)

    def wake():
        threading.Thread(target=_run, daemon=True).start()
    return wake
