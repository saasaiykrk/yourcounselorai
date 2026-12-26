"""AI Reel Studio Phase 1 tests. Unit tests need nothing; the end-to-end test needs ffmpeg (skipped without it).
Run: python -m unittest discover -s video/tests -t . -v"""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from video.reel import captions
from video.reel.edl import EDL, Settings, plan
from video.reel.media import MediaError, Media, validate
from video.reel.transcribe import Word


def W(text, s, e, p=0.95):
    return Word(text, s, e, p)


SPEECH = [W("Hi,", 0.8, 1.1), W("I", 1.2, 1.3), W("am", 1.35, 1.5), W("the", 1.55, 1.7),
          W("I", 1.9, 2.0), W("am", 2.05, 2.2), W("the", 2.25, 2.4), W("person", 2.45, 2.9),
          W("um", 4.0, 4.3), W("who", 4.4, 4.6), W("will", 4.65, 4.85), W("guide", 4.9, 5.3),
          W("you.", 5.35, 5.7)]


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.edl = plan(SPEECH, 8.0)
        self.kinds = [c.kind for c in self.edl.cuts]

    def test_finds_head_tail_pause_filler_and_retake(self):
        for k in ("head", "tail", "pause", "filler", "retake"):
            self.assertIn(k, self.kinds, k)

    def test_retake_cuts_the_first_take_and_asks_for_review(self):
        r = next(c for c in self.edl.cuts if c.kind == "retake")
        self.assertEqual(r.words_removed, ["I", "am", "the"])
        self.assertTrue(r.review)
        kept = [w.text for w, _, _ in self.edl.kept_words()]
        self.assertEqual(kept, ["Hi,", "I", "am", "the", "person", "who", "will", "guide", "you."])

    def test_no_cut_lands_inside_a_kept_word(self):
        kept = {id(w) for w, _, _ in self.edl.kept_words()}
        for w in SPEECH:
            if id(w) in kept:
                for c in self.edl.cuts:
                    if c.applied:
                        self.assertFalse(c.start < w.end and c.end > w.start, (c, w))

    def test_pauses_keep_a_breath(self):
        for c in self.edl.cuts:
            if c.kind == "pause":
                before = max(w.end for w in SPEECH if w.end <= c.start)
                self.assertGreaterEqual(round(c.start - before, 3), Settings.pad_after)

    def test_every_cut_can_be_undone(self):
        for c in self.edl.cuts:
            c.applied = False
        self.assertEqual(self.edl.keeps(), [(0.0, 8.0)])
        self.assertEqual(len(self.edl.kept_words()), len(SPEECH))

    def test_undoing_the_filler_brings_back_only_that_word(self):
        before = {w.text for w, _, _ in self.edl.kept_words()}
        next(c for c in self.edl.cuts if c.kind == "filler").applied = False
        after = {w.text for w, _, _ in self.edl.kept_words()}
        self.assertEqual(after - before, {"um"})

    def test_a_word_repeated_across_a_sentence_break_is_not_a_retake(self):
        edl = plan([W("about", 0.1, 0.4), W("sleep.", 0.5, 0.9), W("Sleep", 1.0, 1.4), W("matters.", 1.5, 2.0)], 2.5)
        self.assertNotIn("retake", [c.kind for c in edl.cuts])
        self.assertEqual(len(edl.kept_words()), 4)

    def test_a_repeated_word_after_a_long_pause_or_capital_is_not_a_stutter(self):
        # Whisper often drops the full stop: "about sleep … Sleep matters"
        edl = plan([W("about", 0.1, 0.4), W("sleep", 0.5, 0.9), W("Sleep", 2.9, 3.3), W("matters", 3.4, 3.9)], 4.5)
        self.assertNotIn("retake", [c.kind for c in edl.cuts])
        edl = plan([W("the", 0.1, 0.3), W("The", 0.4, 0.6), W("end", 0.7, 0.9)], 1.5)
        self.assertNotIn("retake", [c.kind for c in edl.cuts])
        edl = plan([W("the", 0.1, 0.3), W("the", 0.4, 0.6), W("end", 0.7, 0.9)], 1.5)
        self.assertIn("retake", [c.kind for c in edl.cuts], "a quick stutter is still caught")

    def test_unsure_fillers_stay(self):
        edl = plan([W("so", 0.5, 0.7), W("um", 0.8, 1.0, p=0.3), W("yes", 1.1, 1.4)], 2.0)
        self.assertNotIn("filler", [c.kind for c in edl.cuts])

    def test_output_time_mapping_and_json_round_trip(self):
        self.assertIsNone(self.edl.to_output_time(3.5))       # inside the long pause
        self.assertAlmostEqual(self.edl.to_output_time(0.8), 0.15, places=2)
        again = EDL.from_json(json.loads(json.dumps(self.edl.to_json())))
        self.assertEqual(again.keeps(), self.edl.keeps())
        self.assertLess(self.edl.output_duration(), 8.0)

    def test_no_words_means_no_cuts(self):
        self.assertEqual(plan([], 5.0).keeps(), [(0.0, 5.0)])

    def test_works_for_long_videos(self):
        words, t = [], 0.5
        for i in range(400):                                   # about 3 minutes of speech
            words.append(W(f"w{i}", t, t + 0.3))
            t += 0.45 if i % 10 else 1.4
        edl = plan(words, t + 1)
        self.assertEqual(len(edl.kept_words()), 400)
        self.assertLess(edl.output_duration(), t + 1)


class CaptionTests(unittest.TestCase):
    def test_lines_are_short_and_break_at_punctuation(self):
        edl = plan(SPEECH, 8.0)
        ls = captions.lines(edl, captions.CaptionStyle())
        self.assertTrue(all(len(line) <= 4 for line in ls))
        self.assertEqual([t for t, _, _ in ls[0]], ["Hi,"])

    def test_ass_has_one_event_per_word_with_highlight_and_escaping(self):
        edl = plan([W("{bad}", 0.2, 0.5), W("word\\", 0.6, 0.9)], 1.5)
        text = captions.ass(edl)
        self.assertIn("PlayResY: 1920", text)
        self.assertEqual(text.count("Dialogue:"), 2)
        self.assertNotIn("{bad}", text)
        self.assertIn("\\c&H004DD8FF", text)


class ValidateTests(unittest.TestCase):
    def test_limits(self):
        ok = Media(60, 1080, 1920, 30, True, 0)
        validate(ok)
        validate(Media(600, 1080, 1920, 30, True, 0))         # owner, 26 Dec 2026: counsellors up to 10 minutes
        with self.assertRaisesRegex(MediaError, "up to 10 minutes long"):
            validate(Media(601, 1080, 1920, 30, True, 0))
        validate(Media(900, 1080, 1920, 30, True, 0), 900)    # admins: up to 15 minutes
        with self.assertRaisesRegex(MediaError, "up to 1 minute long"):
            validate(Media(75, 1080, 1920, 30, True, 0), 60)
        for bad in (Media(700, 1080, 1920, 30, True, 0), Media(60, 1080, 1920, 30, False, 0),
                    Media(2, 1080, 1920, 30, True, 0), Media(60, 200, 150, 30, True, 0)):
            with self.assertRaises(MediaError):
                validate(bad)


def make_clip(path: Path, words: list[Word], duration: float, size: str = "640x360"):
    """A test video whose sound is on exactly while each 'word' is spoken (a tone), silent otherwise."""
    on = "+".join(f"between(t,{w.start},{w.end})" for w in words)
    subprocess_run([shutil.which("ffmpeg"), "-v", "error", "-y",
                    "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=25:duration={duration}",
                    "-f", "lavfi", "-i", f"sine=frequency=220:sample_rate=48000:duration={duration}",
                    "-filter_complex", f"[1:a]volume=0.3,volume=enable='not({on})':volume=0[a]",
                    "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                    "-shortest", str(path)])


def subprocess_run(args):
    import subprocess
    subprocess.run(args, check=True, capture_output=True)


class FakeTranscriber:
    def __init__(self, words):
        self._words = words

    def words(self, audio_path, language=None):
        self.audio_path = audio_path
        return list(self._words)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg not installed")
class EndToEndTests(unittest.TestCase):
    def run_clip(self, size, duration=8.0, mode="edited"):
        from video.reel.pipeline import run
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        src = tmp / "raw.mp4"
        make_clip(src, SPEECH, duration, size)
        before = src.read_bytes()
        t = FakeTranscriber(SPEECH)
        report = run(src, tmp / "job", t, mode=mode)
        self.assertEqual(src.read_bytes(), before, "the original upload is never changed")
        return tmp / "job", report

    def test_landscape_upload_becomes_a_checked_vertical_reel(self):
        job, report = self.run_clip("640x360")
        q = report["quality"]
        self.assertTrue(q["passed"], q)
        for f in ("reel_1080.mp4", "reel_720.mp4", "cover.jpg", "edl.json", "transcript.json", "captions.ass",
                  "report.json"):
            self.assertTrue((job / f).exists(), f)
        self.assertFalse((job / "speech.wav").exists(), "temporary audio is removed")
        self.assertLess(q["duration"], 8.0)

    def test_full_video_mode_keeps_every_second(self):
        job, report = self.run_clip("640x360", mode="full")
        self.assertTrue(report["quality"]["passed"], report["quality"])
        self.assertAlmostEqual(report["quality"]["duration"], 8.0, delta=0.15)
        edl = json.loads((job / "edl.json").read_text())
        self.assertEqual(edl["cuts"], [])
        self.assertIn("Dialogue:", (job / "captions.ass").read_text(), "captions are still added")

    def test_vertical_upload(self):
        _, report = self.run_clip("540x960")
        self.assertTrue(report["quality"]["passed"], report["quality"])


@unittest.skipUnless(os.environ.get("REEL_REAL_WHISPER") and shutil.which("espeak-ng"), "set REEL_REAL_WHISPER=1 (CI)")
class RealWhisperTests(unittest.TestCase):
    """Real speech recognition (faster-whisper, downloads a small free model) on generated speech with long pauses
    and a retake. Runs in CI, where the model can be downloaded."""

    def test_real_speech_is_transcribed_trimmed_and_checked(self):
        import subprocess
        from video.reel.pipeline import run
        from video.reel.transcribe import FasterWhisper
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        parts = ["Hello, I am your counsellor.", "Today we talk about sleep.", "Sleep matters for your mood."]
        wavs = []
        for i, text in enumerate(parts):
            wavs.append(tmp / f"p{i}.wav")
            subprocess.run(["espeak-ng", "-s", "150", "-w", str(wavs[-1]), text], check=True)
        silence = tmp / "gap.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono", "-t",
                        "1.5", str(silence)], check=True)
        lst = tmp / "list.txt"
        lst.write_text("".join(f"file '{p}'\nfile '{silence}'\n" for p in wavs))
        speech = tmp / "speech.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), str(speech)],
                       check=True)
        src = tmp / "raw.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30",
                        "-i", str(speech), "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                        str(src)], check=True)
        report = run(src, tmp / "job", FasterWhisper("base.en"), language="en")
        words = json.loads((tmp / "job" / "transcript.json").read_text())
        heard = " ".join(w["text"].lower() for w in words)
        for needle in ("counsellor", "sleep", "mood"):
            self.assertIn(needle[:5], heard, heard)
        print("heard:", json.dumps([(w["text"], w["start"], w["end"]) for w in words]))
        self.assertIn("pause", report["steps"]["plan"]["cuts"], report["steps"]["plan"])
        self.assertNotIn("retake", report["steps"]["plan"]["cuts"], "this script has no retakes")
        self.assertTrue(report["quality"]["passed"], report["quality"])
        print("real whisper report:", json.dumps(report))


if __name__ == "__main__":
    unittest.main()
