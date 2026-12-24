"""Spoken filming notes, smarter pauses and the looping music bed (owner, 24 December 2026).
Run: python -m unittest video.tests.test_spoken_notes -v"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from video.reel import edl as edl_mod, finishing, spoken_notes
from video.reel.edl import EDL, Settings, pause_kind, plan
from video.reel.transcribe import Word


def say(text, gap=0.1, pauses=None):
    """Words with times; pauses = {index: extra seconds of silence after that word}."""
    out, t = [], 0.5
    for i, tok in enumerate(text.split()):
        out.append(Word(tok, round(t, 3), round(t + 0.3, 3), 0.95))
        t += 0.3 + gap + (pauses or {}).get(i, 0)
    return out


class FindTests(unittest.TestCase):
    def test_instructions_are_found(self):
        w = say("This is wrong. Editor, cut that. Sleep matters. Editor, zoom in. Look here. Editor music off. "
                "Breathe slowly. Editor, music on. Thank you.")
        self.assertEqual([n.kind for n in spoken_notes.find(w)], ["cut", "zoom", "music_off", "music_on"])

    def test_hindi_and_hinglish(self):
        self.assertEqual([n.kind for n in spoken_notes.find(say("Yeh galat hai. एडिटर, hatao. Phir se."))], ["cut"])
        self.assertEqual([n.kind for n in spoken_notes.find(say("Editor zoom karo. Dekhiye."))], ["zoom"])

    def test_ordinary_speech_is_left_alone(self):
        for text in ("My editor said the cut was fine.", "The editor of the magazine loves music.",
                     "Editor, I think you should know this.", "Dear editor, please cut the price."):
            self.assertEqual(spoken_notes.find(say(text)), [], text)


class ApplyTests(unittest.TestCase):
    def run_notes(self, text, **kw):
        w = say(text, **kw)
        e = plan(w, w[-1].end + 1)
        a = spoken_notes.apply(e, spoken_notes.find(e.words))
        kept = " ".join(x.text for x, _, _ in e.kept_words())
        return e, a, kept

    def test_cut_that_removes_the_sentence_and_the_instruction(self):
        e, a, kept = self.run_notes("Sleep is easy. Wrong line here. Editor, cut that. Sleep is important.")
        self.assertEqual(kept, "Sleep is easy. Sleep is important.")
        removed = [c for c in e.cuts if c.kind == "note_cut"]
        self.assertEqual((removed[0].words_removed, removed[0].review), (["Wrong", "line", "here."], True),
                         "shown to the counsellor, who can undo it")
        self.assertEqual(a.report, {"notes": {"cut": 1}, "ai_tokens": 0})

    def test_zoom_and_music(self):
        e, a, kept = self.run_notes("Hello there. Editor, zoom in. Look at this point. Editor, music off. "
                                    "Breathe in slowly now. Editor, music on. Thanks.")
        self.assertEqual(kept, "Hello there. Look at this point. Breathe in slowly now. Thanks.")
        self.assertEqual(len(a.zooms), 1)
        z = spoken_notes.to_output(e, a.zooms)[0]
        look = next(s for x, s, _ in e.kept_words() if x.text == "Look")
        self.assertAlmostEqual(z[0], look, delta=0.05)
        self.assertGreater(z[1] - z[0], 1.0, "until the sentence ends (the next instruction is cut out)")
        q = spoken_notes.to_output(e, a.quiet)
        self.assertEqual(len(q), 1)
        breathe = next(s for x, s, _ in e.kept_words() if x.text == "Breathe")
        thanks = next(s for x, s, _ in e.kept_words() if x.text == "Thanks.")
        self.assertAlmostEqual(q[0][0], breathe, delta=0.05)
        self.assertLessEqual(q[0][1], thanks + 0.05)

    def test_music_off_without_on_lasts_ten_seconds(self):
        w = say("Editor, music off. Hello.")
        a = spoken_notes.apply(EDL(30, w, []), spoken_notes.find(w))
        self.assertAlmostEqual(a.quiet[0][1] - a.quiet[0][0], spoken_notes.QUIET_DEFAULT)


class PauseTests(unittest.TestCase):
    def test_pause_kinds(self):
        self.assertEqual(pause_kind(Word("thinking", 0, 1), 0.8), "mid")
        self.assertEqual(pause_kind(Word("first,", 0, 1), 0.8), "comma")
        self.assertEqual(pause_kind(Word("done.", 0, 1), 0.8), "flow")
        self.assertEqual(pause_kind(Word("done.", 0, 1), 2.0), "topic")
        self.assertEqual(pause_kind(Word("हूँ।", 0, 1), 0.8), "flow")

    def test_kept_pauses_follow_the_meaning(self):
        w = say("one two, three. four. five six", pauses={0: 1, 1: 1, 2: 1, 3: 2})
        e = plan(w, w[-1].end + 1)
        gaps = []
        for (a, sa, ea), (b, sb, eb) in zip(e.kept_words(), e.kept_words()[1:]):
            gaps.append(round(sb - ea, 2))
        self.assertEqual(gaps[:4], [0.2, 0.25, 0.4, 0.7])
        self.assertAlmostEqual(gaps[4], 0.1, delta=0.01, msg="a short natural gap is never touched")

    def test_the_old_behaviour_is_one_switch_away(self):
        w = say("one. two", pauses={0: 2})
        e = plan(w, w[-1].end + 1, Settings(smart_pauses=False))
        (a, _, ea), (b, sb, _) = e.kept_words()
        self.assertAlmostEqual(sb - ea, 0.2, delta=0.01)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg not installed")
class MusicTests(unittest.TestCase):
    def test_a_short_track_loops_to_any_length(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        track = tmp / "calm.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=330:duration=8",
                        str(track)], check=True)
        bed = finishing.loop_bed(track, 30.0, tmp / "bed.wav", xfade=3)
        d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                  str(bed)], capture_output=True, text=True).stdout)
        self.assertAlmostEqual(d, 30.0, delta=0.1)

    def test_the_library_is_ours_and_every_track_loops_at_the_chosen_volume(self):
        tracks = finishing.library()
        self.assertEqual(len(tracks), 50)
        self.assertEqual({t["mood"] for t in tracks}, {"calm", "soothing", "emotional", "hopeful", "lofi",
                                                       "uplifting", "focus", "intro"})
        self.assertTrue(all(9 <= t["seconds"] <= 40 for t in tracks), "short loops")
        for t in tracks:
            self.assertTrue((finishing.TRACKS / t["file"]).exists(), t["id"])
            self.assertIn("Original music", t["licence"])
        self.assertEqual(finishing.pick("new_day", "calm")["id"], "new_day", "the counsellor's choice wins")
        self.assertEqual(finishing.pick(None, "focus", "job1"), finishing.pick(None, "focus", "job1"), "repeatable")
        self.assertIsNone(finishing.pick(None, "jazz"))
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        levels = {}
        for level in ("low", "high"):
            bed = finishing.music("calm", 20.0, tmp / f"{level}.wav", track="soft_piano", level=level)
            out = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(bed), "-af", "loudnorm=print_format=json", "-f",
                                  "null", "-"], capture_output=True, text=True).stderr
            levels[level] = float(json.loads(out[out.rindex("{"):out.rindex("}") + 1])["input_i"])
        self.assertAlmostEqual(levels["low"], finishing.MUSIC_LEVELS["low"], delta=1.5)
        self.assertAlmostEqual(levels["high"], finishing.MUSIC_LEVELS["high"], delta=1.5)
        self.assertLess(levels["high"], -14, "even high stays under the voice")

    def test_the_editor_chooses_the_mood_from_what_is_said(self):
        pick = finishing.choose_mood
        self.assertEqual(pick("after my loss I felt so alone and sad".split(), 4, "uplifting")[0], "emotional",
                         "a heavy topic never gets upbeat music")
        self.assertEqual(pick("when anxiety and panic come breathe slowly".split(), 4, "uplifting")[0], "soothing")
        self.assertEqual(pick("build confidence and motivation every day start now go".split(), 3, None)[0],
                         "uplifting")
        self.assertEqual(pick("build confidence and motivation".split(), 4, None)[0], "hopeful", "slower speech")
        self.assertEqual(pick("three study tips for your exam".split(), 4, None)[0], "lofi")
        self.assertEqual(pick("chinta aur ghabrahat mein saans lijiye".split(), 4, None)[0], "soothing")
        self.assertEqual(pick("hello everyone welcome back".split(), 4, "focus"), ("focus", "the style of the reel"))

    def test_an_intro_plays_once_then_the_voice_carries_on(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        intro = next(t for t in finishing.library() if t["mood"] == "intro")
        bed = finishing.music("intro", 40.0, tmp / "bed.wav", track=intro["id"])
        out = subprocess.run(["ffmpeg", "-hide_banner", "-ss", str(intro["seconds"] + 2), "-i", str(bed), "-af",
                              "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
        self.assertIn("max_volume: -91", out, "silent after the opener")

    def test_quiet_stretches_fade(self):
        f = finishing.quiet_filter([(2.0, 5.0)])
        self.assertIn("clip(max((2.00-t)/0.6,(t-5.00)/0.6),0,1)", f)
        self.assertEqual(finishing.quiet_filter(None), "")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg not installed")
class EndToEndTests(unittest.TestCase):
    def test_a_recording_with_spoken_notes(self):
        from video.reel.pipeline import run
        from video.tests.test_reel import FakeTranscriber, make_clip
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        w = say("Hello friends. Wrong start here. Editor, cut that. Editor, zoom in. Sleep matters a lot. "
                "Editor, music off. Breathe slowly. Thank you.", gap=0.12)
        src = tmp / "raw.mp4"
        make_clip(src, w, w[-1].end + 1.0, "640x360")
        report = run(src, tmp / "job", FakeTranscriber(w), mode="edited", music="warm_glow", music_level="high",
                     ai=lambda x: None)
        self.assertTrue(report["quality"]["passed"], report["quality"])
        self.assertEqual(report["spoken_notes"]["notes"], {"cut": 1, "zoom": 1, "music_off": 1})
        e = EDL.from_json(json.loads((tmp / "job" / "edl.json").read_text()))
        kept = " ".join(x.text for x, _, _ in e.kept_words())
        self.assertNotIn("Editor", kept)
        self.assertNotIn("Wrong", kept)
        self.assertEqual(report["steps"]["render"]["track"],
                         "Warm glow")
        self.assertIn("Sleep matters a lot.", kept)


if __name__ == "__main__":
    unittest.main()
