"""Reel jobs: queue, retries, worker, storage keys, API. Run: python -m unittest discover -s video/tests -t . -v"""
import importlib.util
import json
import os
import shutil
import tempfile
import unittest
import uuid
from datetime import timedelta
from pathlib import Path

from video.reel import jobs as jobs_mod
from video.reel.jobs import MemoryJobs
from video.reel.storage import LocalStorage
from video.reel.worker import GENERIC, clean_expired, process_one
from video.tests.test_reel import SPEECH, FakeTranscriber, make_clip

CID = "11111111-1111-1111-1111-111111111111"


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.j = MemoryJobs()

    def test_lifecycle_and_ownership(self):
        job = self.j.create(CID, "edited", {"end_card": "follow"})
        self.assertEqual(job["status"], "awaiting_upload")
        self.assertTrue(job["source_key"].startswith(f"reels/{CID}/"))
        self.assertIsNone(self.j.claim(), "not uploaded yet")
        self.assertFalse(self.j.queue(job["id"], "someone-else"))
        self.assertIsNone(self.j.get(job["id"], "someone-else"))
        self.assertTrue(self.j.queue(job["id"], CID))
        got = self.j.claim()
        self.assertEqual((got["id"], got["status"], got["attempts"]), (job["id"], "running", 1))
        self.assertIsNone(self.j.claim(), "one worker per job")

    def test_retries_stop_after_three_attempts(self):
        job = self.j.create(CID, "edited", {})
        self.j.queue(job["id"], CID)
        for attempt in range(1, 4):
            self.assertEqual(self.j.claim()["attempts"], attempt)
            self.j.fail(job["id"], "boom", retry=True)
        self.assertEqual(self.j.get(job["id"])["status"], "failed")
        self.assertIsNone(self.j.claim())

    def test_a_stuck_job_is_picked_up_again(self):
        job = self.j.create(CID, "edited", {})
        self.j.queue(job["id"], CID)
        self.j.claim()
        self.j._rows[job["id"]]["claimed_at"] -= jobs_mod.STALE + timedelta(minutes=1)
        self.assertEqual(self.j.claim()["attempts"], 2)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.j, self.s = MemoryJobs(), LocalStorage(self.tmp / "store")

    def upload(self, mode="edited", clip=True):
        job = self.j.create(CID, mode, {})
        p = self.s.path(job["source_key"])
        p.parent.mkdir(parents=True)
        if clip:
            make_clip(p.with_suffix(".mp4"), SPEECH, 8.0)
            p.with_suffix(".mp4").rename(p)            # stored keys have no extension
        else:
            p.write_bytes(b"this is not a video")
        self.j.queue(job["id"], CID)
        return job

    def test_worker_edits_and_stores_the_results(self):
        job = self.upload()
        steps = []
        orig = self.j.step
        self.j.step = lambda jid, s: (steps.append(s), orig(jid, s))
        self.assertEqual(process_one(self.j, self.s, FakeTranscriber(SPEECH), self.tmp), job["id"])
        done = self.j.get(job["id"])
        self.assertEqual(done["status"], "done", done["error"])
        self.assertEqual(steps, ["inspect", "transcribe", "plan", "render", "check"])
        for key in done["outputs"].values():
            self.assertTrue(self.s.exists(key), key)
        self.assertTrue(self.s.exists(job["source_key"]), "the original is kept")
        self.assertTrue(done["report"]["quality"]["passed"], done["report"]["quality"])
        self.assertEqual(list(self.tmp.glob("reel-*")), [], "work folder cleaned up")
        self.assertIsNone(process_one(self.j, self.s, FakeTranscriber(SPEECH), self.tmp), "queue empty")

    def test_the_editor_ai_is_asked_for_this_counsellor(self):
        """BYOK Scale (owner, 26 Dec 2026): the AI editor runs on the counsellor's own Gemini key, so it is told whose
        reel this is. A failing AI never stops the reel: the free planner takes over."""
        job = self.upload()
        seen = []

        def ai(inputs, cid=None):
            seen.append(cid)
            raise RuntimeError("their key failed")
        ai.per_counsellor = True
        process_one(self.j, self.s, FakeTranscriber(SPEECH), self.tmp, ai=ai)
        self.assertEqual(seen, [CID])
        self.assertEqual(self.j.get(job["id"])["status"], "done")

    def test_ethics_check_of_the_spoken_words_only_when_chosen(self):
        # Owner, 19 Dec 2026: counsellors choose whether the Ethics Guard reads their own spoken words.
        seen = []

        def word_guard(text):
            seen.append(text)
            return [{"message": "No guarantees or cure claims.", "fix": "Describe what you offer.", "phrase": "cure"}]
        job = self.upload()
        process_one(self.j, self.s, FakeTranscriber(SPEECH), self.tmp, word_guard=word_guard)
        self.assertEqual(seen, [], "off unless the counsellor turns it on")
        self.assertNotIn("word_check", self.j.get(job["id"])["report"])
        job = self.j.create(CID, "edited", {"check_words": True})
        p = self.s.path(job["source_key"])
        p.parent.mkdir(parents=True)
        make_clip(p.with_suffix(".mp4"), SPEECH, 8.0)
        p.with_suffix(".mp4").rename(p)
        self.j.queue(job["id"], CID)
        process_one(self.j, self.s, FakeTranscriber(SPEECH), self.tmp, word_guard=word_guard)
        done = self.j.get(job["id"])
        self.assertEqual(done["status"], "done", "a flag never stops the reel")
        self.assertEqual(len(seen), 1)
        self.assertEqual(done["report"]["word_check"][0]["phrase"], "cure")

    def test_spoken_check_uses_the_ethics_guard_and_never_returns_identifiers(self):
        from video.reel.worker import spoken_check
        found = spoken_check("This therapy will cure your anxiety.")
        self.assertTrue(any(f["phrase"] == "cure" for f in found), found)
        self.assertTrue(all(set(f) == {"message", "fix", "phrase"} for f in found))
        self.assertEqual(spoken_check("Small steps help. Be kind to yourself."), [])
        ids = spoken_check("Call me on 9876543210 or write to meera@example.com")
        self.assertTrue(ids, "identifiers are flagged")
        for f in ids:
            self.assertNotIn("9876543210", str(f))
            self.assertNotIn("meera@example.com", str(f))

    def test_a_crash_logs_the_step_and_code_place_but_no_text(self):
        # The live log said only "failed: KeyError"; it should also say which step and which line of our code.
        job = self.upload()
        boom = lambda *a, **k: {}["secret words"]   # noqa: E731
        from video.reel import pipeline
        orig, pipeline.run = pipeline.run, boom
        try:
            with self.assertLogs("reel.worker", "WARNING") as logs:
                process_one(self.j, self.s, FakeTranscriber(SPEECH), self.tmp)
        finally:
            pipeline.run = orig
        line = " ".join(logs.output)
        self.assertIn("KeyError", line)
        self.assertIn("test_jobs.py:", line)
        self.assertNotIn("secret words", line, "no message text in the log")
        self.assertEqual(self.j.get(job["id"])["error"], GENERIC)

    def test_an_ffmpeg_failure_logs_ffmpegs_own_last_line(self):
        # Live: "failed at attempt 1: RuntimeError" and nothing more. FFmpeg's error line is tool output, not words.
        from video.reel import pipeline
        from video.reel.media import ToolError
        job = self.upload()

        def boom(*a, **k):
            raise ToolError("ffmpeg", "[Parsed_crop_2 @ 0x1] Invalid too big or non positive size for width '1094'\n"
                                      "[Parsed_crop_2 @ 0x1] Failed to configure input pad on Parsed_crop_2\n"
                                      "[fc#0 @ 0x2] Error reinitializing filters!\n"
                                      "[fc#0 @ 0x2] Terminating thread with return code -22 (Invalid argument)\n")
        orig, pipeline.run = pipeline.run, boom
        try:
            with self.assertLogs("reel.worker", "WARNING") as logs:
                process_one(self.j, self.s, FakeTranscriber(SPEECH), self.tmp)
        finally:
            pipeline.run = orig
        line = " ".join(logs.output)
        # Live it logged only the last line ("Terminating thread"); the cause is the lines above it.
        self.assertIn("Invalid too big or non positive size for width '1094'", line)
        self.assertNotIn("Terminating thread", line)
        self.assertRegex(line, r"source \d+x\d+ rot -?\d+ \d+(\.\d+)?fps", "the video's shape, to rebuild it")
        self.assertEqual(self.j.get(job["id"])["error"], GENERIC)

    def test_an_unusable_file_fails_with_a_clear_message_and_no_retry(self):
        job = self.upload(clip=False)
        process_one(self.j, self.s, FakeTranscriber(SPEECH), self.tmp)
        failed = self.j.get(job["id"])
        self.assertEqual(failed["status"], "failed", "a bad file is not retried")
        self.assertIn("couldn't read this video", failed["error"])
        self.assertNotEqual(failed["error"], GENERIC)

    def test_a_crash_is_retried(self):
        job = self.upload()

        class Broken:
            def words(self, *a, **k):
                raise RuntimeError("model crashed")
        process_one(self.j, self.s, Broken(), self.tmp)
        self.assertEqual(self.j.get(job["id"])["status"], "queued")
        process_one(self.j, self.s, FakeTranscriber(SPEECH), self.tmp)
        self.assertEqual(self.j.get(job["id"])["status"], "done")

    def test_delivery_uses_the_credit_and_a_final_failure_gives_it_back(self):
        settled = []
        ok = self.upload()
        self.j._rows[ok["id"]]["options"]["funding"] = "credit"
        process_one(self.j, self.s, FakeTranscriber(SPEECH), self.tmp, settle=lambda j, d: settled.append(d))
        bad = self.upload(clip=False)
        process_one(self.j, self.s, FakeTranscriber(SPEECH), self.tmp, settle=lambda j, d: settled.append(d))
        self.assertEqual(settled, [True, False])
        self.assertEqual(self.j.get(bad["id"])["status"], "failed")

    def test_a_file_longer_than_the_phone_said_needs_more_credits_or_is_refused(self):
        from unittest import mock
        from video.reel import worker
        from video.reel.media import Media, MediaError
        asked = []
        job = {"id": "j1", "options": {"funding": "credit", "credits": 2}}
        with mock.patch.object(worker, "probe", lambda _src: Media(160, 1080, 1920, 30, True, 0)):
            worker._charge_length(job, "src", lambda j, n: asked.append(n) or True)
            self.assertEqual(asked, [4], "2:40 needs 6 credits; 2 were held")
            with self.assertRaisesRegex(MediaError, "2:40 long and needs 6 credits"):
                worker._charge_length(job, "src", lambda j, n: False)
            worker._charge_length({"id": "j2", "options": {"funding": "credit", "credits": 6}}, "src",
                                  lambda j, n: self.fail("enough was held"))
            worker._charge_length({"id": "j3", "options": {"funding": "free"}}, "src",
                                  lambda j, n: self.fail("free: nothing to charge"))

    def test_expired_files_are_deleted(self):
        job = self.upload()
        process_one(self.j, self.s, FakeTranscriber(SPEECH), self.tmp)
        self.j._rows[job["id"]]["expires_at"] -= jobs_mod.RETENTION
        self.assertEqual(clean_expired(self.j, self.s), 1)
        self.assertFalse(self.s.exists(job["source_key"]))
        self.assertEqual(self.j.get(job["id"])["status"], "expired")


    def test_spelling_check_then_edit_with_corrections(self):
        job = self.j.create(CID, "edited", {"review": True})
        p = self.s.path(job["source_key"])
        p.parent.mkdir(parents=True)
        make_clip(p.with_suffix(".mp4"), SPEECH, 8.0)
        p.with_suffix(".mp4").rename(p)
        self.j.queue(job["id"], CID)
        process_one(self.j, self.s, FakeTranscriber(SPEECH), self.tmp)
        waiting = self.j.get(job["id"])
        self.assertEqual((waiting["status"], waiting["step"]), ("awaiting_review", "review"))
        self.assertIsNone(self.j.claim(), "waits for the counsellor (up to 10 minutes)")
        self.assertTrue(self.j.approve(job["id"], CID, {"7": "personne"}))
        process_one(self.j, self.s, FakeTranscriber([]), self.tmp)      # transcript reused, not re-heard
        done = self.j.get(job["id"])
        self.assertEqual(done["status"], "done", done["error"])
        self.s.get(f"{job['source_key'].rsplit('/', 1)[0]}/transcript.json", self.tmp / "t.json")
        texts = [w["text"] for w in __import__("json").loads((self.tmp / "t.json").read_text())]
        self.assertIn("personne", texts, "the correction is used in captions")

    def test_spelling_check_continues_by_itself(self):
        job = self.j.create(CID, "edited", {"review": True})
        self.j._rows[job["id"]].update(status="awaiting_review")
        self.j._rows[job["id"]]["updated_at"] -= jobs_mod.REVIEW_TIMEOUT + timedelta(seconds=5)
        got = self.j.claim()
        self.assertEqual(got["id"], job["id"])
        self.assertTrue(got["options"]["reviewed"])

    def test_files_live_24_hours(self):
        self.assertEqual(jobs_mod.RETENTION, timedelta(hours=24))


class StorageTests(unittest.TestCase):
    def test_keys_cannot_escape_the_folder(self):
        s = LocalStorage("/tmp/x")
        for bad in ("../etc/passwd", "/abs", "a/../../b", "a//b", ""):
            with self.assertRaises(ValueError):
                s.path(bad)


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("fastapi", "httpx")), "app deps missing")
class ApiTests(unittest.TestCase):
    def setUp(self):
        from fastapi import FastAPI, HTTPException
        from fastapi.testclient import TestClient
        from video.reel import api
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.j, self.s = MemoryJobs(), LocalStorage(self.tmp)
        app = FastAPI()

        def clinician(x_who: str = CID):
            if x_who == "nobody":
                raise HTTPException(403, "registration not yet verified")
            if x_who == "admin":
                return {"id": "33333333-3333-3333-3333-333333333333", "is_admin": True}
            return {"id": x_who}
        api.install(app, self.j, self.s, clinician)
        self.c = TestClient(app)
        self.body = {"content_type": "video/mp4", "size_bytes": 1000, "no_client_confirmed": True}

    def test_create_upload_start_and_progress(self):
        r = self.c.post("/v1/reels", json=self.body)
        self.assertEqual(r.status_code, 200, r.text)
        job = r.json()
        self.assertEqual(job["upload"]["method"], "PUT")
        self.assertEqual(self.c.post(f"/v1/reels/{job['id']}/start").status_code, 409, "not uploaded yet")
        p = self.s.path(self.j.get(job["id"])["source_key"])
        p.parent.mkdir(parents=True)
        p.write_bytes(b"x")
        started = self.c.post(f"/v1/reels/{job['id']}/start").json()
        self.assertEqual(started["status"], "queued")
        got = self.c.get(f"/v1/reels/{job['id']}").json()
        self.assertEqual(got["steps"][0], "Checking your video")
        self.assertNotIn("downloads", got)
        self.assertEqual(len(self.c.get("/v1/reels").json()["reels"]), 1)

    def test_checks(self):
        cases = [({**self.body, "no_client_confirmed": False}, 422), ({**self.body, "content_type": "text/html"}, 415),
                 ({**self.body, "size_bytes": 10**10}, 413), ({**self.body, "mode": "weird"}, 422),
                 ({**self.body, "options": {"handle": "bad handle!"}}, 422),
                 ({**self.body, "options": {"end_card": "buy"}}, 422)]
        for body, code in cases:
            self.assertEqual(self.c.post("/v1/reels", json=body).status_code, code, body)
        self.assertEqual(self.c.post("/v1/reels", json=self.body, params={"x_who": "nobody"}).status_code, 403)

    def test_others_cannot_see_or_delete_my_reel(self):
        jid = self.c.post("/v1/reels", json=self.body).json()["id"]
        other = {"x_who": "22222222-2222-2222-2222-222222222222"}
        self.assertEqual(self.c.get(f"/v1/reels/{jid}", params=other).status_code, 404)
        self.assertEqual(self.c.delete(f"/v1/reels/{jid}", params=other).status_code, 404)
        self.assertEqual(self.c.delete(f"/v1/reels/{jid}").status_code, 200)
        self.assertEqual(self.c.get(f"/v1/reels/{jid}").status_code, 404)
        self.assertEqual(self.c.get("/v1/reels/not-a-uuid").status_code, 422)

    def test_options_are_checked(self):
        for bad in ({"shape": "2:1"}, {"preset": "nope"}, {"intensity": "max"}, {"spellings": ["x" * 41]},
                    {"music": "rock"}, {"framing": "wide"}):
            self.assertEqual(self.c.post("/v1/reels", json={**self.body, "options": bad}).status_code, 422, bad)
        for bad in ({"music": "rock_song"}, {"music_level": "max"}):
            self.assertEqual(self.c.post("/v1/reels", json={**self.body, "options": bad}).status_code, 422, bad)
        r = self.c.post("/v1/reels", json={**self.body, "options": {"music": "soft_piano", "music_level": "low"}})
        self.assertEqual(r.status_code, 200, "a track from our library, at a chosen volume")
        ok = {"shape": "9:16", "preset": "calm_counsellor", "intensity": "natural", "spellings": ["Meera"], "music": "off",
              "script": "Hello"}
        self.assertEqual(self.c.post("/v1/reels", json={**self.body, "options": ok}).status_code, 200)

    def test_counsellors_edit_up_to_ten_minutes_and_admins_up_to_fifteen(self):
        # Owner, 26 Dec 2026: counsellors are charged by the minute, up to 10 minutes (3 GB); admins 15.
        big = {**self.body, "size_bytes": 3 * 1024 ** 3 + 1}
        el = {"edit_list": "Main psychologist hoon|FACE|Slow zoom in|||3"}
        self.assertEqual(self.c.post("/v1/reels", json={**big, "options": el}).status_code, 413,
                         "an edit list doesn't open longer videos to counsellors")
        mine = self.c.post("/v1/reels", json={**self.body, "options": {"max_seconds": 900}}).json()
        self.assertEqual(self.j.get(mine["id"])["options"]["max_seconds"], 600, "set by the server, never the app")
        self.assertEqual(self.c.get("/v1/reels/credits").json()["max_seconds"], 600)
        r = self.c.post("/v1/reels", json={**self.body, "seconds": 615})
        self.assertEqual(r.status_code, 422)
        self.assertIn("up to 10 minutes", r.json()["detail"])
        ok = self.c.post("/v1/reels", json={**self.body, "seconds": 160}).json()
        self.assertEqual(self.j.get(ok["id"])["options"]["seconds"], 160, "the length the phone read")
        admin = self.c.post("/v1/reels", json={**self.body, "size_bytes": 2 * 1024 ** 3, "seconds": 880,
                                               "options": el}, params={"x_who": "admin"})
        self.assertEqual(admin.status_code, 200, admin.text)
        self.assertEqual(self.j.get(admin.json()["id"])["options"]["max_seconds"], 900)
        self.assertEqual(self.c.get("/v1/reels/credits", params={"x_who": "admin"}).json()["max_seconds"], 900)
        from video.reel.worker import _limit
        self.assertEqual((_limit({}), _limit({"max_seconds": 900}), _limit({"max_seconds": 99999}),
                          _limit({"max_seconds": "x"})), (600, 900, 900, 600))

    def test_an_edit_list_is_checked_tidied_and_allows_a_long_video(self):
        el = 'Main psychologist hoon|TEXT|Small name strip, lower left: your name, Psychologist|None|None|4\n'
        big = {**self.body, "size_bytes": 2 * 1024 ** 3}
        over = {**self.body, "size_bytes": 3 * 1024 ** 3 + 1}
        self.assertEqual(self.c.post("/v1/reels", json=over).status_code, 413, "owner, 26 Dec 2026: 3 GB")
        self.assertEqual(self.c.post("/v1/reels", json=big).status_code, 200, "a 10-minute phone video fits")
        r = self.c.post("/v1/reels", json={**big, "options": {"edit_list": "# header only\n" + el}},
                        params={"x_who": "admin"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.j.get(r.json()["id"])["options"]["edit_list"],
                         "Main psychologist hoon|TEXT|Small name strip, lower left: your name, Psychologist|||4")
        self.assertEqual(self.c.post("/v1/reels", json={**self.body, "options": {"edit_list": "no rows here"}})
                         .status_code, 422)
        r = self.c.post("/v1/reels", json={**self.body, "options": {
            "edit_list": "Call me|TEXT|Riya Sharma 9876543210 riya@example.com|None|None|3"}})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (422, "identifiers_detected"))
        self.assertNotIn("9876543210", r.text, "identifier values are never returned")

    def test_spelling_check_endpoints_and_done(self):
        jid = self.c.post("/v1/reels", json=self.body).json()["id"]
        self.assertEqual(self.c.get(f"/v1/reels/{jid}/transcript").status_code, 409, "not ready yet")
        self.assertEqual(self.c.post(f"/v1/reels/{jid}/transcript", json={}).status_code, 409)
        job = self.j.get(jid)
        prefix = job["source_key"].rsplit("/", 1)[0]
        (self.tmp / prefix).mkdir(parents=True)
        (self.tmp / prefix / "transcript.json").write_text('[{"text": "Hi", "start": 0.1, "end": 0.3, "prob": 1}]')
        self.j._rows[jid]["status"] = "awaiting_review"
        self.assertEqual(self.c.get(f"/v1/reels/{jid}/transcript").json()["words"][0]["text"], "Hi")
        r = self.c.post(f"/v1/reels/{jid}/transcript", json={"corrections": {"0": "Hello", "x": "bad"}})
        self.assertEqual(r.json()["status"], "queued")
        self.assertEqual(self.j.get(jid)["options"]["corrections"], {"0": "Hello"})
        self.assertEqual(self.c.post(f"/v1/reels/{jid}/done").status_code, 200)
        self.assertFalse((self.tmp / prefix).exists(), "files deleted on Done")
        self.assertEqual(self.j.get(jid)["status"], "expired")

    def test_new_look_options_are_checked(self):
        ok = {"preset": "news_desk", "caption_style": "one_word", "layout": "stage", "custom_colours": True,
              "studio_voice": False, "notes": "Show a pen when I say write", "language": "hinglish",
              "check_words": True, "caption_place": "top"}
        r = self.c.post("/v1/reels", json={**self.body, "options": ok})
        self.assertEqual(r.status_code, 200)
        self.assertIs(self.j.get(r.json()["id"])["options"]["check_words"], True)
        self.assertEqual(self.j.get(r.json()["id"])["options"]["caption_place"], "top")
        for bad in ({"caption_style": "comic"}, {"layout": "split"}, {"notes": "x" * 501}, {"language": "klingon"},
                    {"caption_place": "left"}):
            self.assertEqual(self.c.post("/v1/reels", json={**self.body, "options": bad}).status_code, 422, bad)

    def test_the_word_check_reaches_the_app(self):
        jid = self.c.post("/v1/reels", json=self.body).json()["id"]
        flag = {"message": "No guarantees or cure claims.", "fix": "Describe what you offer.", "phrase": "cure"}
        self.j.finish(jid, {"quality": {"passed": True}, "word_check": [flag]}, {})
        self.assertEqual(self.c.get(f"/v1/reels/{jid}").json()["result"]["word_check"], [flag])
        jid2 = self.c.post("/v1/reels", json=self.body).json()["id"]
        self.j.finish(jid2, {"quality": {"passed": True}}, {})
        self.assertIsNone(self.c.get(f"/v1/reels/{jid2}").json()["result"]["word_check"], "not chosen: no section")

    def test_spelling_check_by_sentence(self):
        jid = self.c.post("/v1/reels", json=self.body).json()["id"]
        prefix = self.j.get(jid)["source_key"].rsplit("/", 1)[0]
        (self.tmp / prefix).mkdir(parents=True)
        words = [{"text": t, "start": i, "end": i + 0.5, "prob": 1}
                 for i, t in enumerate("Write it with a pain. Then rest.".split())]
        (self.tmp / prefix / "transcript.json").write_text(json.dumps(words))
        self.j._rows[jid]["status"] = "awaiting_review"
        lines = self.c.get(f"/v1/reels/{jid}/transcript").json()["lines"]
        self.assertEqual([(x["from"], x["to"], x["text"]) for x in lines],
                         [(0, 4, "Write it with a pain."), (5, 6, "Then rest.")])
        r = self.c.post(f"/v1/reels/{jid}/transcript", json={"lines": {"0-4": "Write it with a pen."}})
        self.assertEqual(r.json()["status"], "queued")
        self.assertEqual(self.j.get(jid)["options"]["corrections"], {"4": "pen."})

    def test_at_most_three_reels_in_progress(self):
        for _ in range(3):
            self.assertEqual(self.c.post("/v1/reels", json=self.body).status_code, 200)
        self.assertEqual(self.c.post("/v1/reels", json=self.body).status_code, 429)
        for r in self.j._rows.values():                       # videos that never arrived
            r["created_at"] -= timedelta(minutes=31)
        self.assertEqual(self.c.post("/v1/reels", json=self.body).status_code, 200, "abandoned uploads expire")


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("fastapi", "httpx")), "app deps missing")
class PaymentTests(unittest.TestCase):
    """Start holds one credit (or answers 402 with the offer); delete before delivery gives it back."""

    def setUp(self):
        from fastapi import FastAPI, HTTPException
        from fastapi.testclient import TestClient
        from video.reel import api
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.j, self.s = MemoryJobs(), LocalStorage(self.tmp)
        test = self

        class FakeBilling:
            credits, settled = 2, []

            def reel_status(self, c):
                return {"pricing": True, "credits": self.credits, "offer": {"price": 3900}}

            def reel_authorize(self, c, key, credits):
                test.billing.asked = [*getattr(test.billing, "asked", []), credits]
                if self.credits < credits:
                    raise HTTPException(402, {"error": "payment_required", "offer": {"price": 3900}})
                self.credits -= credits
                return "credit"

            def reel_settle(self, cid, key, funding, delivered):
                test.billing.settled.append((key, funding, delivered))
        self.billing = FakeBilling()
        app = FastAPI()
        api.install(app, self.j, self.s, lambda: {"id": CID}, billing=self.billing)
        self.c = TestClient(app)

    def start(self, seconds=None, who=None):
        jid = self.c.post("/v1/reels", json={"content_type": "video/mp4", "size_bytes": 10, "seconds": seconds,
                                              "no_client_confirmed": True}).json()["id"]
        p = self.s.path(self.j.get(jid)["source_key"])
        p.parent.mkdir(parents=True)
        p.write_bytes(b"x")
        return jid, self.c.post(f"/v1/reels/{jid}/start")

    def test_credit_held_then_402_when_none_left_and_given_back_on_delete(self):
        self.assertEqual(self.c.get("/v1/reels/credits").json()["credits"], 2)
        jid, r = self.start()
        self.assertEqual(r.status_code, 200)
        self.assertEqual((self.j.get(jid)["options"]["funding"], self.j.get(jid)["options"]["credits"]), ("credit", 2),
                         "length not known: charged as 1 minute (the worker checks the file)")
        _, r2 = self.start()
        self.assertEqual(r2.status_code, 402)
        self.assertEqual(r2.json()["detail"]["offer"]["price"], 3900)
        self.c.delete(f"/v1/reels/{jid}")
        self.assertEqual(self.billing.settled, [(jid, "credit", False)])

    def test_a_video_is_charged_two_credits_a_minute_from_the_length_the_phone_read(self):
        self.billing.credits = 20
        for seconds, credits in ((65, 2), (160, 6), (600, 20)):
            self.billing.credits = 20
            jid, r = self.start(seconds)
            self.assertEqual((r.status_code, self.j.get(jid)["options"]["credits"]), (200, credits), seconds)
        self.assertEqual(self.billing.asked[-3:], [2, 6, 20])


URL = os.environ.get("TEST_DATABASE_URL", "")


@unittest.skipUnless(URL and importlib.util.find_spec("psycopg"), "set TEST_DATABASE_URL")
class DbJobsTests(unittest.TestCase):
    def test_db_queue(self):
        import psycopg
        from psycopg.rows import dict_row
        from video.reel.jobs import DbJobs
        cid = str(uuid.uuid4())
        with psycopg.connect(URL, autocommit=True) as c:
            c.execute("insert into auth.users (id, email) values (%s,%s)", (cid, f"r-{cid[:6]}@test"))
            c.execute("""insert into clinicians (id, role, registration_body, level, verification_status,
                           consent_version) values (%s,'psychologist','RCI','L2','verified','v1')""", (cid,))

        def conn():
            return psycopg.connect(URL, autocommit=True, row_factory=dict_row)
        j = DbJobs(conn)
        job = j.create(cid, "full", {"end_card": "none"})
        self.assertEqual(job["status"], "awaiting_upload")
        self.assertTrue(j.queue(job["id"], cid))
        got = j.claim()
        while got and str(got["id"]) != str(job["id"]):     # other tests' leftovers
            j.fail(got["id"], "x", retry=False)
            got = j.claim()
        self.assertEqual(got["attempts"], 1)
        j.await_review(job["id"])
        self.assertTrue(j.approve(job["id"], cid, {"0": "Hello"}))
        got = j.claim()
        while got and str(got["id"]) != str(job["id"]):
            j.fail(got["id"], "x", retry=False)
            got = j.claim()
        self.assertEqual(got["options"]["corrections"], {"0": "Hello"})
        j.step(job["id"], "render")
        j.finish(job["id"], {"seconds": 1}, {"cover": "k"})
        done = j.get(job["id"], cid)
        self.assertEqual((done["status"], done["outputs"], done["mode"]), ("done", {"cover": "k"}, "full"))
        self.assertIsNone(j.get(job["id"], str(uuid.uuid4())))
        self.assertEqual(len(j.mine(cid)), 1)
        self.assertIsNotNone(j.delete(job["id"], cid))


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("fastapi", "httpx")), "app deps missing")
class SwitchOnTests(unittest.TestCase):
    """Live test for admins first; the worker is started only when a reel is queued (pay per use)."""

    def make(self, admins_only, who):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from video.reel import api
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        self.j, self.s, self.woken = MemoryJobs(), LocalStorage(tmp), []
        app = FastAPI()
        api.install(app, self.j, self.s, lambda: who, wake=lambda: self.woken.append(1), admins_only=admins_only)
        return TestClient(app)

    def test_admins_only_hides_reels_from_others(self):
        self.assertEqual(self.make(True, {"id": CID}).get("/v1/reels/credits").status_code, 404)
        self.assertEqual(self.make(True, {"id": CID, "is_admin": True}).get("/v1/reels/credits").status_code, 200)
        self.assertEqual(self.make(False, {"id": CID}).get("/v1/reels/credits").status_code, 200)

    def test_start_and_spelling_fix_wake_the_worker(self):
        c = self.make(False, {"id": CID})
        jid = c.post("/v1/reels", json={"content_type": "video/mp4", "size_bytes": 5,
                                         "no_client_confirmed": True}).json()["id"]
        p = self.s.path(self.j.get(jid)["source_key"])
        p.parent.mkdir(parents=True)
        p.write_bytes(b"x")
        c.post(f"/v1/reels/{jid}/start")
        self.assertEqual(len(self.woken), 1)
        self.j._rows[jid]["status"] = "awaiting_review"
        self.assertEqual(self.j.reviews_waiting(), 1)
        c.post(f"/v1/reels/{jid}/transcript", json={"corrections": {}})
        self.assertEqual(len(self.woken), 2)

    def test_waker_posts_to_the_job_once_configured(self):
        import time
        from video.reel.wake import make_waker
        self.assertIsNone(make_waker(""))
        calls = []
        make_waker("projects/p/locations/r/jobs/reel-worker", post=calls.append)()
        time.sleep(0.2)
        self.assertEqual(calls, ["projects/p/locations/r/jobs/reel-worker"])
