"""Phase 5: finishing. Run: python -m unittest discover -s video/tests -t . -v"""
import importlib.util
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from video.reel import finishing
from video.reel.media import loudness, probe
from video.tests.test_editor import TALK
from video.tests.test_reel import FakeTranscriber, make_clip

HAVE = shutil.which("ffmpeg") and importlib.util.find_spec("cv2")


class RuleTests(unittest.TestCase):
    def test_sound_effects_are_restrained(self):
        items = [{"component": "title", "start": 0.2}, {"component": "keyword", "start": 1.0},
                 {"component": "counter", "start": 3.5}, {"component": "end_card", "start": 9.0}]
        self.assertEqual(finishing.sfx_cues(items, "natural", "dynamic_viral"), [], "natural: none")
        self.assertEqual(finishing.sfx_cues(items, "viral", "calm_counsellor"), [], "calm styles: none")
        cues = finishing.sfx_cues(items, "viral", "dynamic_viral")
        self.assertEqual([k for _, k in cues], ["whoosh", "pop", "whoosh"], "at most one every 2.5 s")

    def test_colour_only_when_needed(self):
        self.assertIn("gamma=1.18", finishing.colour_filter(50))
        self.assertIn("gamma=0.9", finishing.colour_filter(220))
        self.assertEqual(finishing.colour_filter(50, keep_original=True), "")
        self.assertEqual(finishing.colour_filter(None), "")


@unittest.skipUnless(HAVE, "needs ffmpeg + opencv")
class RenderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_generated_music_and_effects_are_ours_and_quiet(self):
        bed = finishing.music("calm", 6.0, self.tmp / "m.wav")
        self.assertAlmostEqual(probe_audio_seconds(bed), 6.0, delta=0.1)
        lufs = loudness(bed)["lufs"]               # owner, 24 Dec 2026: -28 was almost silent on phones
        self.assertLess(lufs, -18, "still well under the voice (-14)")
        self.assertGreater(lufs, -27, "and heard")
        for kind in finishing.SFX_SOURCES:
            self.assertGreater(finishing.sfx(kind, self.tmp / f"{kind}.wav").stat().st_size, 1000)

    def test_reel_with_music_also_comes_without_music_and_with_logo(self):
        from video.reel.pipeline import run
        make_clip(self.tmp / "raw.mp4", TALK, 9.0, "1280x720")
        logo = self.tmp / "logo.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=200x200", "-frames:v",
                        "1", str(logo)], check=True)
        r = run(self.tmp / "raw.mp4", self.tmp / "job", FakeTranscriber(TALK), shape="9:16",
                preset="dynamic_viral", intensity="viral", end_card={"ask": "follow", "handle": "x"}, logo=logo)
        job = self.tmp / "job"
        self.assertTrue(r["quality"]["passed"], r["quality"])
        self.assertEqual(r["steps"]["render"]["music"], "uplifting")
        self.assertGreater(r["steps"]["render"]["sound_effects"], 0)
        self.assertTrue((job / "reel_1080_nomusic.mp4").exists(), "a music-free copy for Instagram music")
        a, b = probe(job / "reel_1080.mp4"), probe(job / "reel_1080_nomusic.mp4")
        self.assertAlmostEqual(a.duration, b.duration, delta=0.1)
        self.assertFalse(list(job.glob("*.wav")), "temporary audio removed")
        # logo: top-right corner is red-ish
        px = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1", "-i", str(job / "reel_1080.mp4"), "-frames:v", "1",
                             "-vf", "crop=20:20:1080-60:180,scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                            capture_output=True).stdout
        self.assertGreater(px[0], 150)
        self.assertLess(px[2], 120)

    def test_music_off(self):
        from video.reel.pipeline import run
        make_clip(self.tmp / "raw.mp4", TALK, 9.0)
        r = run(self.tmp / "raw.mp4", self.tmp / "job", FakeTranscriber(TALK), preset="dynamic_viral",
                intensity="viral", music="off")
        self.assertIsNone(r["steps"]["render"]["music"])
        self.assertFalse((self.tmp / "job" / "reel_1080_nomusic.mp4").exists(), "no music, so one file")


def probe_audio_seconds(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout
    return float(out)


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class MasterTests(unittest.TestCase):
    def test_a_peaky_mix_still_reaches_minus_14(self):
        # Review, 25 Dec 2026: master() measured once and its -2.5 dBFS limiter then held a peaky bell bed back, so
        # finished reels with music came out at -15 to -17 LUFS (CI: -15.01, -15.22) and failed the quality check.
        with tempfile.TemporaryDirectory() as d:
            src, out = Path(d) / "mix.mov", Path(d) / "out.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y",
                            "-f", "lavfi", "-i", "aevalsrc='0.08*sin(2*PI*180*t)*(0.6+0.4*sin(2*PI*3*t))':d=10:s=48000",
                            "-f", "lavfi", "-i", "aevalsrc='0.9*sin(2*PI*1320*t)*exp(-25*mod(t,0.7))':d=10:s=48000",
                            "-f", "lavfi", "-i", "color=c=black:s=320x240:d=10",
                            "-filter_complex", "[0][1]amix=inputs=2:normalize=0[a]", "-map", "2:v", "-map", "[a]",
                            "-c:v", "libx264", "-c:a", "pcm_s16le", "-t", "10", str(src)], check=True)
            finishing.master(src, out)
            lv = loudness(out)
            self.assertLessEqual(abs(lv["lufs"] + 14.0), 1.0, lv)      # the reel's own quality check (pipeline.py)
            self.assertLessEqual(lv["true_peak"], -1.0, lv)
