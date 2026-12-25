"""Owner, 25 December 2026: simple defaults that just work.
- An upright (9:16) recording stays full screen by default: the presenter and logo are never cut into a box.
- A reel never shows the same icon twice."""
import shutil
import tempfile
import unittest
from pathlib import Path

from video.reel import brain, icons
from video.reel.edl import EDL
from video.reel.media import tool
from video.tests.test_reel import SPEECH, FakeTranscriber, make_clip

HAS_FFMPEG = shutil.which(tool("ffmpeg")) is not None


@unittest.skipUnless(HAS_FFMPEG, "needs ffmpeg")
class FullScreenTests(unittest.TestCase):
    def _layout(self, size: str, **kw) -> str:
        from video.reel.pipeline import run
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        src = tmp / "raw.mp4"
        make_clip(src, SPEECH, 8.0, size)
        return run(src, tmp / "job", FakeTranscriber(SPEECH), music="off", **kw)["steps"]["plan"]["layout"]

    def test_an_upright_video_stays_full_screen_by_default(self):
        self.assertEqual(self._layout("360x640"), "full", "the default vibe (Clean Explainer) used to box it")

    def test_a_wide_video_made_into_a_reel_still_gets_the_box(self):
        self.assertEqual(self._layout("640x360", shape="9:16"), "stage")

    def test_the_box_stays_when_the_counsellor_picks_it(self):
        self.assertEqual(self._layout("360x640", layout="stage"), "stage")


class IconVarietyTests(unittest.TestCase):
    def _edl(self, text: str) -> EDL:
        from video.reel.edl import plan
        from video.reel.transcribe import Word
        words = [Word(t, i * 0.4, i * 0.4 + 0.35) for i, t in enumerate(text.split())]
        return plan(words, len(words) * 0.4 + 0.5)

    def test_no_icon_twice_and_writing_words_come_last(self):
        edl = self._edl("Hello friends, welcome back. Write down your anxiety tonight. Write about your sleep tomorrow. "
                        "Write one goal now. Write what makes you happy. Write it again later today.")
        p = brain.Plan(caption_style="clean")
        brain.rule_scenes(edl, p, 6)
        got = [sc["icon"] for sc in p.scenes]
        self.assertTrue(got, "scenes were added")
        self.assertEqual(len(got), len(set(got)), f"an icon repeated: {got}")
        self.assertNotIn(icons.find("write"), got[:3], "the main idea (anxiety, sleep, goal) before the pencil")

    def test_the_ai_plan_drops_a_repeated_icon(self):
        edl = self._edl("Sleep matters. Sleep heals. Sleep resets you.")
        raw = {"scenes": [{"from_word": 0, "to_word": 1, "icon": "sleep", "headline": "Sleep matters"},
                          {"from_word": 2, "to_word": 3, "icon": "sleep", "headline": "Sleep heals"}]}
        preset, _ = brain.preset_for("clean_explainer")
        p, dropped = brain.validate(raw, edl, preset, "dynamic", 3.0)
        self.assertEqual([sc["headline"] for sc in p.scenes], ["Sleep matters"])
        self.assertEqual(dropped, 1)
