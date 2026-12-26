"""Covers: the designed default, any moment of the reel, the counsellor's own picture, Instagram and YouTube sizes.
Run: python -m unittest discover -s video/tests -t . -v"""
import importlib.util
import shutil
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from video.reel import cover, jobs as jobs_mod
from video.reel.jobs import MemoryJobs
from video.reel.storage import LocalStorage
from video.tests.test_reel import SPEECH, FakeTranscriber, make_clip

CID = "11111111-1111-1111-1111-111111111111"
HAS_CV = importlib.util.find_spec("cv2") is not None


class CoverMathTests(unittest.TestCase):
    def test_a_reel_moment_maps_to_the_source(self):
        keeps = [(1.0, 3.0), (5.0, 9.0)]                  # the reel plays 1–3 s, then 5–9 s of the source
        self.assertEqual(cover.source_time(keeps, 0.5), 1.5)
        self.assertEqual(cover.source_time(keeps, 2.5), 5.5)
        self.assertEqual(cover.source_time(keeps, 99), 8.95)

    def test_best_prefers_the_higher_score_then_the_earlier(self):
        self.assertEqual(cover.best([{"score": 2}, {"score": 3.5}, {"score": 3.5}]), 1)
        self.assertEqual(cover.best([]), 0)

    @unittest.skipUnless(HAS_CV, "opencv missing")
    def test_the_crop_keeps_the_face_where_it_belongs(self):
        import numpy as np
        img = np.zeros((1080, 1920, 3), np.uint8)
        img[200:400, 1500:1700] = 255                    # a "face" far to the right of a wide frame
        out = cover.fill(img, 1080, 1920, face=(1500 / 1920, 200 / 1080, 200 / 1920, 200 / 1080), face_y=0.34)
        self.assertEqual(out.shape[:2], (1920, 1080))
        ys, xs = np.nonzero(out[..., 0] > 128)
        self.assertGreater(xs.min(), 0, "the face is in the picture, not cut off")
        self.assertLess(abs(xs.mean() - 540), 60, "centred left to right")


@unittest.skipUnless(HAS_CV and shutil.which("ffmpeg"), "ffmpeg/opencv missing")
class CoverMakeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def picture(self, w=720, h=1280):
        import cv2
        import numpy as np
        p = self.tmp / "pic.png"
        img = np.full((h, w, 3), 90, np.uint8)
        cv2.circle(img, (w // 2, h // 3), w // 6, (180, 200, 230), -1)
        cv2.imwrite(str(p), img)
        return p

    def test_instagram_and_youtube_sizes_with_and_without_a_headline(self):
        from video.reel.media import probe
        from video.reel.vibes import VIBES
        for headline, vibe in (("Why your anxiety spikes at night", "clean_explainer"), ("", "noor"),
                               ("चिंता क्यों बढ़ती है", "hype_punch")):
            d = self.tmp / vibe
            d.mkdir()
            made = cover.make(self.picture(), headline, VIBES[vibe], d)
            ig, yt = probe(made["cover"]), probe(made["cover_youtube"])
            self.assertEqual((ig.width, ig.height), cover.IG)
            self.assertEqual((yt.width, yt.height), cover.YT)
            self.assertLess(made["cover_youtube"].stat().st_size, 2 * 1024 * 1024, "YouTube's 2 MB limit")
            self.assertEqual(sorted(p.name for p in d.iterdir()), ["cover.jpg", "cover_youtube.jpg"], "no leftovers")

    def test_the_headline_sits_inside_the_grid_safe_area(self):
        import cv2
        import numpy as np
        from video.reel.vibes import VIBES
        v = VIBES["hype_punch"]
        img = cv2.imread(str(cover.make(self.picture(), "Small steps help every day", v, self.tmp)["cover"]))
        accent = np.array([int(v.accent[4:6], 16), int(v.accent[2:4], 16), int(v.accent[0:2], 16)])
        rows = np.nonzero((np.abs(img.astype(int) - accent).sum(axis=2) < 40).sum(axis=1) > 50)[0]
        self.assertTrue(len(rows), "the headline label is drawn in the vibe's accent colour")
        self.assertGreaterEqual(rows.min(), cover.SAFE[0])
        self.assertLessEqual(rows.max(), cover.SAFE[1], "inside the middle 4:5 the profile grid shows")

    def test_the_handle_is_a_small_mark_in_the_safe_corner_only_on_a_designed_cover(self):
        import cv2
        import numpy as np
        from video.reel.vibes import VIBES
        pic = self.picture()
        got = {}
        for name, headline, handle in (("plain", "Small steps", ""), ("mark", "Small steps", "dr.meera"),
                                       ("nohead", "", "dr.meera")):
            d = self.tmp / name
            d.mkdir()
            got[name] = {k: cv2.imread(str(p)).astype(int) for k, p in
                         cover.make(pic, headline, VIBES["noor"], d, handle).items()}
        diff = np.abs(got["mark"]["cover"] - got["plain"]["cover"]).sum(axis=2) > 60
        ys, xs = np.nonzero(diff)
        self.assertTrue(len(ys), "the handle is drawn")
        self.assertGreaterEqual(ys.min(), cover.SAFE[0], "inside the grid-safe area")
        self.assertLess(ys.max(), cover.SAFE[0] + 140, "small, at the top")
        self.assertLess(xs.max(), cover.IG[0] / 2, "in the left corner")
        yt = np.abs(got["mark"]["cover_youtube"] - got["plain"]["cover_youtube"]).sum(axis=2) > 60
        ys, xs = np.nonzero(yt)
        self.assertGreaterEqual((ys.min(), xs.min()), (60, 60), "60 px from the edges")
        plain = self.tmp / "p2"
        plain.mkdir()
        bare = cv2.imread(str(cover.make(pic, "", VIBES["noor"], plain)["cover"])).astype(int)
        self.assertEqual(int(np.abs(got["nohead"]["cover"] - bare).max()), 0, "no mark on a plain picture")

    def test_headlines_are_kept_short(self):
        self.assertEqual(cover.short("  one two  three four five six seven eight nine ten eleven "),
                         "one two three four five six seven eight nine")
        self.assertLessEqual(len(cover.short("x" * 100)), cover.MAX_HEADLINE)

    def test_an_unreadable_upload_is_refused(self):
        from video.reel.vibes import VIBES
        bad = self.tmp / "bad.jpg"
        bad.write_bytes(b"not a picture")
        with self.assertRaises(ValueError):
            cover.make(bad, "", VIBES["noor"], self.tmp)


class CoverQueueTests(unittest.TestCase):
    def setUp(self):
        self.j = MemoryJobs()
        self.job = self.j.create(CID, "edited", {})
        self.jid = self.job["id"]

    def finish(self):
        self.j.finish(self.jid, {"cover": {"version": 1, "candidates": []}}, {"cover": "k/cover.jpg"})

    def test_only_a_finished_reel_and_only_its_owner(self):
        self.assertFalse(self.j.request_cover(self.jid, CID, {"frame": 1}), "not ready yet")
        self.finish()
        self.assertFalse(self.j.request_cover(self.jid, "someone-else", {"frame": 1}))
        self.assertTrue(self.j.request_cover(self.jid, CID, {"frame": 1}))
        self.assertIsNone(self.j.claim(), "a cover never re-edits the reel")
        got = self.j.claim_cover()
        self.assertEqual((got["status"], got["options"]["cover_request"]["tries"]), ("done", 1))
        self.assertIsNone(self.j.claim_cover(), "one worker per cover")

    def test_done_merges_outputs_and_keeps_a_newer_request(self):
        self.finish()
        self.j.request_cover(self.jid, CID, {"frame": 1})
        rid = self.j.claim_cover()["options"]["cover_request"]["rid"]
        self.j.request_cover(self.jid, CID, {"frame": 2})             # they changed their mind meanwhile
        self.assertTrue(self.j.cover_done(self.jid, rid, {"cover_youtube": "k/yt.jpg"}, {"version": 2}))
        row = self.j.get(self.jid)
        self.assertEqual(row["status"], "done")
        self.assertEqual(row["outputs"], {"cover": "k/cover.jpg", "cover_youtube": "k/yt.jpg"})
        self.assertEqual(row["report"]["cover"]["version"], 2)
        self.assertEqual(row["options"]["cover_request"]["frame"], 2, "the newer request is still waiting")

    def test_a_stuck_cover_is_tried_again_then_given_up(self):
        self.finish()
        self.j.request_cover(self.jid, CID, {})
        for tries in range(1, jobs_mod.COVER_TRIES + 1):
            got = self.j.claim_cover()
            self.assertEqual(got["options"]["cover_request"]["tries"], tries)
            req = self.j._rows[self.jid]["options"]["cover_request"]
            req["claimed_at"] = (jobs_mod._now() - jobs_mod.COVER_STALE - timedelta(minutes=1)).isoformat()
        self.assertIsNone(self.j.claim_cover())
        row = self.j.get(self.jid)
        self.assertNotIn("cover_request", row["options"])
        self.assertEqual(row["report"]["cover_error"], jobs_mod.COVER_ERROR)
        self.assertEqual(row["status"], "done", "the reel itself is untouched")

    def test_a_failure_is_shown_and_cleared_by_the_next_request(self):
        self.finish()
        self.j.request_cover(self.jid, CID, {})
        rid = self.j.claim_cover()["options"]["cover_request"]["rid"]
        self.j.cover_failed(self.jid, rid, "nope")
        self.assertEqual(self.j.get(self.jid)["report"]["cover_error"], "nope")
        self.j.request_cover(self.jid, CID, {})
        self.assertNotIn("cover_error", self.j.get(self.jid)["report"])

    def test_nothing_is_written_once_the_reel_is_saved(self):
        self.finish()
        self.j.request_cover(self.jid, CID, {})
        rid = self.j.claim_cover()["options"]["cover_request"]["rid"]
        self.j.mark_expired(self.jid)
        self.assertFalse(self.j.cover_done(self.jid, rid, {"cover": "x"}, {}))


@unittest.skipUnless(HAS_CV and shutil.which("ffmpeg"), "ffmpeg/opencv missing")
class CoverWorkerTests(unittest.TestCase):
    def setUp(self):
        from video.reel.worker import process_one
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.j, self.s = MemoryJobs(), LocalStorage(self.tmp / "store")
        job = self.j.create(CID, "edited", {"preset": "clean_explainer"})
        p = self.s.path(job["source_key"])
        p.parent.mkdir(parents=True)
        make_clip(p.with_suffix(".mp4"), SPEECH, 8.0)
        p.with_suffix(".mp4").rename(p)
        self.j.queue(job["id"], CID)
        process_one(self.j, self.s, FakeTranscriber(SPEECH), self.tmp)
        self.jid = job["id"]
        self.prefix = job["source_key"].rsplit("/", 1)[0]

    def run_cover(self, **req):
        from video.reel.worker import process_cover
        self.assertTrue(self.j.request_cover(self.jid, CID, req))
        self.assertEqual(process_cover(self.j, self.s, self.tmp), self.jid)
        self.assertIsNone(process_cover(self.j, self.s, self.tmp), "nothing left")
        return self.j.get(self.jid)

    def test_a_reel_comes_with_a_designed_cover_and_moments_to_pick(self):
        from video.reel.media import probe
        row = self.j.get(self.jid)
        self.assertEqual(row["status"], "done", row["error"])
        out = row["outputs"]
        for name in ("cover", "cover_youtube", "cand_00"):
            self.assertTrue(self.s.exists(out[name]), name)
        self.assertEqual((probe(self.s.path(out["cover"])).width, probe(self.s.path(out["cover"])).height), cover.IG)
        c = row["report"]["cover"]
        self.assertEqual(len(c["candidates"]), len([k for k in out if k.startswith("cand_")]))
        self.assertEqual((c["source"], c["version"], c["first_frame"]), ("design", 1, False))

    def test_a_new_cover_from_a_moment_then_as_the_first_frame_then_off_again(self):
        reel = self.s.path(self.j.get(self.jid)["outputs"]["reel_1080"])
        original = reel.read_bytes()
        row = self.run_cover(frame=3, headline="Small steps help", first_frame=False)
        self.assertEqual(row["status"], "done")
        self.assertEqual(row["report"]["cover"]["frame"], 3)
        self.assertEqual(row["report"]["cover"]["version"], 2)
        self.assertEqual(reel.read_bytes(), original, "the reel is not touched without first frame")
        row = self.run_cover(frame=3, headline="Small steps help", first_frame=True)
        self.assertTrue(row["report"]["cover"]["first_frame"])
        self.assertNotEqual(reel.read_bytes(), original)
        self.assertTrue(self.s.exists(f"{self.prefix}/plain_reel_1080.mp4"), "the untouched reel is kept")
        from video.reel.media import probe
        self.assertAlmostEqual(probe(reel).duration, probe(self.s.path(f"{self.prefix}/plain_reel_1080.mp4")).duration,
                               delta=0.1)
        self.run_cover(first_frame=False)
        self.assertEqual(reel.read_bytes(), original, "taken off again")
        self.assertEqual(list(self.tmp.glob("cover-*")), [], "work folder cleaned up")

    def test_their_own_picture_and_an_unreadable_one(self):
        import cv2
        import numpy as np
        from video.reel.worker import UPLOAD_ERROR
        up = self.s.path(f"{self.prefix}/cover_upload")
        up.write_bytes(b"not a picture")
        row = self.run_cover(upload=True)
        self.assertEqual(row["report"]["cover_error"], UPLOAD_ERROR)
        ok, buf = cv2.imencode(".png", np.full((800, 600, 3), 120, np.uint8))
        up.write_bytes(buf.tobytes())
        row = self.run_cover(upload=True, headline="")
        self.assertNotIn("cover_error", row["report"])
        self.assertEqual(row["report"]["cover"]["source"], "upload")


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("fastapi", "httpx")), "app deps missing")
class CoverApiTests(unittest.TestCase):
    def setUp(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from video.reel import api
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.j, self.s = MemoryJobs(), LocalStorage(self.tmp)
        app = FastAPI()
        self.woken = []
        api.install(app, self.j, self.s, lambda x_who=CID: {"id": x_who}, wake=lambda: self.woken.append(1))
        self.c = TestClient(app)
        job = self.j.create(CID, "edited", {})
        self.jid = job["id"]
        self.prefix = job["source_key"].rsplit("/", 1)[0]

    def finish(self):
        self.j.finish(self.jid, {"quality": {"passed": True}, "cover": {
            "headline": "Small steps", "source": "design", "frame": 2, "best": 2, "version": 1, "first_frame": False,
            "candidates": [{"at": 1.234, "src": 1.5}, {"at": 3.0, "src": 3.4}, {"at": 5.0, "src": 6.1}]}},
            {"cover": f"{self.prefix}/cover.jpg", "cover_youtube": f"{self.prefix}/cover_youtube.jpg",
             "cand_00": f"{self.prefix}/cand_00.jpg"})

    def test_only_when_the_reel_is_ready(self):
        self.assertEqual(self.c.post(f"/v1/reels/{self.jid}/cover", json={}).status_code, 409)
        self.assertEqual(self.c.post(f"/v1/reels/{self.jid}/cover/upload",
                                     json={"content_type": "image/png", "size_bytes": 10}).status_code, 409)
        other = {"x_who": "22222222-2222-2222-2222-222222222222"}
        self.finish()
        self.assertEqual(self.c.post(f"/v1/reels/{self.jid}/cover", json={}, params=other).status_code, 404)

    def test_the_view_shows_the_cover_and_its_downloads(self):
        self.finish()
        got = self.c.get(f"/v1/reels/{self.jid}").json()
        c = got["result"]["cover"]
        self.assertEqual((c["headline"], c["frame"], c["moments"], c["pending"]), ("Small steps", 2, [1.2, 3.0, 5.0],
                                                                                    False))
        self.assertNotIn("src", str(c), "source times stay on the server")
        self.assertIn("cover_youtube", got["downloads"])
        self.assertIn("cand_00", got["downloads"])

    def test_a_headline_goes_through_the_ethics_guard(self):
        self.finish()
        r = self.c.post(f"/v1/reels/{self.jid}/cover", json={"headline": "This will cure your anxiety"})
        self.assertEqual(r.status_code, 422)
        self.assertNotIn("cure your anxiety", r.text, "the message never echoes their text")
        self.assertNotIn("cover_request", self.j.get(self.jid)["options"])
        r = self.c.post(f"/v1/reels/{self.jid}/cover", json={"headline": "Call me on 9876543210"})
        self.assertEqual(r.status_code, 422)
        self.assertNotIn("9876543210", r.text)
        self.assertEqual(self.c.post(f"/v1/reels/{self.jid}/cover", json={"headline": "x" * 61}).status_code, 422)
        r = self.c.post(f"/v1/reels/{self.jid}/cover", json={"headline": "a b c d e f g h i j"})
        self.assertEqual(r.status_code, 422, "at most 9 words on a cover")
        self.assertIn("9 words", r.json()["detail"]["message"])

    def test_a_new_cover_is_queued_and_the_worker_woken(self):
        self.finish()
        r = self.c.post(f"/v1/reels/{self.jid}/cover", json={"frame": 1, "headline": "  Small   steps help ",
                                                               "first_frame": True})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["result"]["cover"]["pending"])
        self.assertEqual(r.json()["status"], "done", "downloads keep working meanwhile")
        req = self.j.get(self.jid)["options"]["cover_request"]
        self.assertEqual((req["frame"], req["headline"], req["first_frame"]), (1, "Small steps help", True))
        self.assertEqual(self.woken, [1])

    def test_up_to_five_new_covers_for_one_reel(self):
        # Owner, 26 Dec 2026: covers are free, but each starts the video server: 5 new ones a reel.
        self.finish()
        for i in range(5):
            r = self.c.post(f"/v1/reels/{self.jid}/cover", json={"frame": 1, "headline": f"Small steps {i}"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.json()["result"]["cover"]["made"], i + 1)
        r = self.c.post(f"/v1/reels/{self.jid}/cover", json={"frame": 1, "headline": "One more"})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (429, "cover_limit"))
        self.assertIn("5 new covers", r.json()["detail"]["message"])

    def test_their_own_picture(self):
        self.finish()
        up = f"/v1/reels/{self.jid}/cover/upload"
        self.assertEqual(self.c.post(up, json={"content_type": "image/gif", "size_bytes": 10}).status_code, 415)
        self.assertEqual(self.c.post(up, json={"content_type": "image/png", "size_bytes": 11 * 2**20}).status_code,
                         413)
        r = self.c.post(up, json={"content_type": "image/png", "size_bytes": 10})
        self.assertEqual(r.json()["upload"]["method"], "PUT")
        self.assertTrue(r.json()["upload"]["url"].endswith("cover_upload"))
        make = f"/v1/reels/{self.jid}/cover"
        self.assertEqual(self.c.post(make, json={"upload": True}).status_code, 422, "no-client tick needed")
        self.assertEqual(self.c.post(make, json={"upload": True, "no_client_confirmed": True}).status_code, 409,
                         "not uploaded yet")
        p = self.s.path(f"{self.prefix}/cover_upload")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
        self.assertEqual(self.c.post(make, json={"upload": True, "no_client_confirmed": True}).status_code, 200)


if __name__ == "__main__":
    unittest.main()
