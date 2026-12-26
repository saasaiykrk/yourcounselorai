"""Developer end-to-end test of the whole Growth Studio journey (runs in CI with REEL_E2E=1):

  script → Ethics Guard → free guide PDF → teleprompter recording → upload → credit held → real Whisper →
  spelling check with a correction → AI editing (cuts, captions, graphics, music, end card) → quality checks →
  credit used → downloads (with and without music) → Done deletes the files.

Real: schema check, Ethics Guard, PDF engine, FFmpeg, faster-whisper, the reel API, queue, worker and storage
(local folder). Stand-ins: the AI-written script and guide text (a fixed sample: CI has no Gemini access),
the recording (espeak-ng reads the script, with a retake, a filler and long pauses, over a moving test picture),
Razorpay and Google Cloud Storage. Outputs are saved to $E2E_OUT for people to watch.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
READY = (os.environ.get("REEL_E2E") and shutil.which("espeak-ng") and shutil.which("ffmpeg")
         and all(importlib.util.find_spec(m) for m in ("faster_whisper", "fastapi", "httpx", "weasyprint", "cv2")))


def _say(text: str, dest: Path) -> Path:
    subprocess.run(["espeak-ng", "-s", "145", "-w", str(dest), text], check=True)
    return dest


def _silence(seconds: float, dest: Path) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono", "-t",
                    str(seconds), str(dest)], check=True)
    return dest


def record_take(script: dict, work: Path) -> Path:
    """What a counsellor's teleprompter take sounds like: every beat read aloud, with a false start before the
    second beat, an "um", and long pauses between beats. Vertical 1080×1920, like the app's recordings."""
    parts = []
    beats = [b["spoken"] for b in script["beats"]]
    first_words = " ".join(beats[1].split()[:3])
    lines = [beats[0], "um", f"{first_words}", beats[1], beats[2], beats[3]]
    for i, line in enumerate(lines):
        parts.append(_say(line, work / f"l{i}.wav"))
        parts.append(_silence(1.6 if i != 2 else 0.4, work / f"s{i}.wav"))
    lst = work / "list.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    voice = work / "voice.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), str(voice)],
                   check=True)
    take = work / "take.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30",
                    "-i", str(voice), "-shortest", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(take)], check=True)
    return take


@unittest.skipUnless(READY, "set REEL_E2E=1 (CI: espeak-ng, ffmpeg, faster-whisper, weasyprint, opencv)")
class StudioEndToEnd(unittest.TestCase):
    def test_script_to_finished_reel(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from app.growth import core, guard, guide_render
        from video.reel import api
        from video.reel.jobs import MemoryJobs
        from video.reel.storage import LocalStorage
        from video.reel.transcribe import FasterWhisper
        from video.reel.worker import process_one

        out = Path(os.environ.get("E2E_OUT") or tempfile.mkdtemp())
        out.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, work, True)
        log = {}

        # 1. Script (the AI's answer: a fixed sample) passes the schema and the Ethics Guard.
        script = json.loads((HERE / "e2e" / "sample_script.json").read_text())
        self.assertEqual(core.validate(script, core.schema("script")), [])
        spoken = " ".join(b["spoken"] for b in script["beats"])
        verdict = guard.check("script", {"hook": script["hooks"][0], "spoken": spoken,
                                         "caption": script["caption"]["first_line"]})
        self.assertFalse(verdict.block, verdict.to_json())
        log["script"] = {"title": script["title"], "guard_blocked": verdict.block}

        # 2. Free guide PDF from the same topic (real PDF engine, 2 pages at most).
        guide = json.loads((Path(core.RULES) / "examples" / "guide-cheat_sheet.json").read_text())
        brand = {"display_name": "Dr. Test", "colour_primary": "#0F5F63", "colour_accent": "#F2A65A"}
        pdf, pages = guide_render.render(guide, brand, guide_type="cheat_sheet", look="clean", branding="own",
                                         language="en")
        (out / "free-guide.pdf").write_bytes(pdf)
        self.assertLessEqual(pages, 2)
        log["guide"] = {"pages": pages, "bytes": len(pdf)}

        # 3. Teleprompter take.
        take = record_take(script, work)

        # 4. The app: create, upload, start (one Complete reel credit is held).
        jobs, storage = MemoryJobs(), LocalStorage(work / "bucket")

        class Billing:
            credits, settled = 10, []

            def reel_status(self, c):
                return {"pricing": True, "credits": self.credits, "offer": None}

            def reel_authorize(self, c, key, credits=2):       # 2 credits a minute of the video
                self.credits -= credits
                return "credit"

            def reel_settle(self, cid, key, funding, delivered):
                Billing.settled.append((funding, delivered))
        billing = Billing()
        app = FastAPI()
        cid = "11111111-1111-1111-1111-111111111111"
        api.install(app, jobs, storage, lambda: {"id": cid}, billing=billing)
        client = TestClient(app)
        body = {"content_type": "video/mp4", "size_bytes": take.stat().st_size, "no_client_confirmed": True,
                "options": {"shape": "9:16", "preset": "dynamic_viral", "intensity": "viral", "music": "auto",
                            "end_card": "comment", "handle": "dr.test", "review": True,
                            "script": spoken, "spellings": ["SLEEP"]}}
        job = client.post("/v1/reels", json=body).json()
        dest = storage.path(jobs.get(job["id"])["source_key"])
        dest.parent.mkdir(parents=True)
        shutil.copyfile(take, dest)                                   # the signed-URL upload
        self.assertEqual(client.post(f"/v1/reels/{job['id']}/start").json()["status"], "queued")

        def settle(j, delivered):
            billing.reel_settle(j["clinician_id"], str(j["id"]), j["options"].get("funding"), delivered)

        # 5. Worker pass 1: real Whisper, then the spelling check.
        whisper = FasterWhisper("base.en")
        process_one(jobs, storage, whisper, work, settle=settle)
        self.assertEqual(client.get(f"/v1/reels/{job['id']}").json()["status"], "awaiting_review")
        words = client.get(f"/v1/reels/{job['id']}/transcript").json()["words"]
        heard = " ".join(w["text"] for w in words)
        log["heard"] = heard
        fix = next((w for w in words if w["text"].strip(".,!?").lower() == "breathe"), words[0])
        client.post(f"/v1/reels/{job['id']}/transcript", json={"corrections": {str(fix["i"]): "BREATHE"}})

        # 6. Worker pass 2: the full edit.
        process_one(jobs, storage, whisper, work, settle=settle)
        done = client.get(f"/v1/reels/{job['id']}").json()
        self.assertEqual(done["status"], "done", done.get("error"))
        report = jobs.get(job["id"])["report"]
        log["report"] = report
        q = report["quality"]
        self.assertTrue(q["passed"], q)
        self.assertEqual(q["size"], "1080x1920")
        plan = report["steps"]["plan"]
        self.assertIn("pause", plan["cuts"])
        self.assertIn("end_card", plan["graphics"])
        self.assertGreaterEqual(report["steps"]["transcribe"]["script_check"]["match"], 0.6,
                                report["steps"]["transcribe"]["script_check"])
        self.assertLess(q["duration"], report["steps"]["inspect"]["duration"], "pauses and the false start cut")
        self.assertEqual({k for k in done["downloads"] if not k.startswith("cand_")},
                         {"reel_1080", "reel_720", "reel_1080_nomusic", "cover", "cover_youtube"})
        self.assertTrue(any(k.startswith("cand_") for k in done["downloads"]), "moments to pick a cover from")
        self.assertEqual(Billing.settled, [("credit", True)], "the held credit is used on delivery")
        prefix = jobs.get(job["id"])["source_key"].rsplit("/", 1)[0]
        captions = storage.path(f"{prefix}/plan.json").read_text()
        self.assertIn("BREATHE", (storage.path(f"{prefix}/transcript.json").read_text()), "correction kept")

        for name in ("reel_1080.mp4", "reel_1080_nomusic.mp4", "reel_720.mp4", "cover.jpg", "plan.json",
                     "edl.json"):
            shutil.copyfile(storage.path(f"{prefix}/{name}"), out / name)
        (out / "e2e-report.json").write_text(json.dumps(log, indent=2, default=str))
        self.assertTrue(captions)

        # 7. Done: files deleted now.
        client.post(f"/v1/reels/{job['id']}/done")
        self.assertFalse(storage.path(prefix).exists())
        print("E2E OK:", json.dumps({"guide": log["guide"], "quality": q, "cuts": plan["cuts"],
                                     "graphics": plan["graphics"], "seconds": report["seconds"]}))


if __name__ == "__main__":
    unittest.main()
