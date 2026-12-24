"""The Yebook-style edit: vibes, stage layout, icon scenes, caption styles, Hinglish, transcription hints and the
sentence-by-sentence spelling check."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from video.reel import brain, captions, icons, scenes, translit, vibes
from video.reel.align import EMPTY, apply_corrections, line_corrections, transcript_lines
from video.reel.edl import plan
from video.reel.layout import Output, plan_stage, zones
from video.reel.transcribe import Word, hints_for, listen
from video.tests.test_editor import TALK, W, m

LONG = [W(t, 0.3 + i * 0.45, 0.3 + i * 0.45 + 0.35) for i, t in enumerate(
    ("Do you overthink at night? Write your thoughts in a journal. Set one small goal each day. Breathe slowly "
     "when stress rises. Talk to a friend you trust. Good sleep is the key to a calm mind.").split())]


class IconTests(unittest.TestCase):
    def test_every_word_has_a_picture_file_and_unknown_words_get_none(self):
        for word, code in icons.SYNONYMS.items():
            self.assertIsNotNone(icons.path(code), word)
        self.assertEqual(icons.find("pen"), "1f58a")
        self.assertEqual(icons.find("Goals"), icons.find("goal"))
        self.assertIsNone(icons.find("qwertyuiop"))
        self.assertIsNone(icons.find(""))

    def test_licence_notice_ships_with_the_icons(self):
        self.assertIn("Apache License", (icons.DIR / "NOTICE.md").read_text())


class VibeTests(unittest.TestCase):
    def test_eleven_vibes_and_old_names_still_work(self):
        self.assertEqual(len(vibes.VIBES), 11)
        self.assertEqual(vibes.get("calm_counsellor").key, "calm_story")
        self.assertEqual(vibes.get("nope").key, vibes.DEFAULT)
        for v in vibes.VIBES.values():
            self.assertIn(v.caption, captions.STYLES, v.key)
            self.assertIn(v.layout, ("stage", "full"))

    def test_every_vibe_has_a_dark_background_and_light_text(self):
        for v in vibes.VIBES.values():
            if v.key == "desi_masti" or v.key == "layer_cut":      # bright colour vibes, never white
                self.assertLess(vibes.luminance(v.bg[0]), 0.8, v.key)
                continue
            self.assertLess(vibes.luminance(v.bg[0]), 0.2, v.key)
            self.assertGreater(vibes.luminance(v.text), 0.8, v.key)

    def test_stage_geometry_keeps_captions_above_the_buttons(self):
        st = vibes.stage_geometry(1080, 1920)
        self.assertGreater(st.title_y, st.box_y + st.box_h)
        self.assertLess(st.title_y + 60, 1920 - st.caption_margin - 100, "title clear of the captions")
        self.assertGreaterEqual(st.caption_margin, int(1920 * 0.22), "captions above Instagram's buttons")

    def test_backgrounds_are_drawn(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        st = vibes.stage_geometry(540, 960)
        for v in vibes.VIBES.values():
            p = vibes.background(v, 540, 960, tmp / f"{v.key}.png",
                                 box=(st.box_x, st.box_y, st.box_w, st.box_h, st.radius), glow=(0.5, 0.5, 0.2))
            self.assertGreater(p.stat().st_size, 1000, v.key)

    def test_stage_frame_crops_around_the_face_into_the_box(self):
        from video.tests.test_editor import FACE_LEFT
        out = Output("9:16", 1080, 1920)
        st = vibes.stage_geometry(1080, 1920)
        f = plan_stage(m(1920, 1080), FACE_LEFT, out, (st.box_x, st.box_y, st.box_w, st.box_h, st.radius))
        self.assertEqual(f.mode, "stage")
        self.assertAlmostEqual(f.crop_w / f.crop_h, st.box_w / st.box_h, places=2)
        z = zones(out, f, st)
        self.assertFalse(z.captions_top)
        self.assertEqual(z.caption_y, st.caption_margin)


class SceneTests(unittest.TestCase):
    def setUp(self):
        self.edl = plan(LONG, LONG[-1].end + 1)

    def test_free_planner_puts_icon_scenes_on_key_ideas(self):
        p = brain.make_plan(self.edl, "clean_explainer", "dynamic")
        self.assertGreaterEqual(len(p.scenes), 2)
        for sc in p.scenes:
            self.assertIsNotNone(icons.path(sc["icon"]))
            self.assertLessEqual(len(sc["headline"]), brain.HEADLINE_CHARS)
        self.assertNotEqual(p.scenes[0]["from_word"], 0, "the opening line is left to the hook")
        self.assertTrue(p.topic)

    def test_viral_has_more_scenes_than_natural(self):
        nat = brain.make_plan(self.edl, "hype_punch", "natural")
        vir = brain.make_plan(self.edl, "hype_punch", "viral")
        self.assertGreaterEqual(len(vir.scenes), len(nat.scenes))

    def test_when_the_ai_items_are_all_dropped_the_free_planner_fills_in(self):
        raw = {"emphasis": [3], "graphics": [{"component": "keyword", "from_word": 5, "to_word": 5,
                                              "props": {"text": "guaranteed results"}}],
               "scenes": [{"from_word": 6, "to_word": 8, "icon": "zzz-unknown", "headline": "Journal"}],
               "post_caption": "x"}
        p = brain.make_plan(self.edl, "hype_punch", "dynamic", ai=lambda i: raw)
        self.assertEqual(p.source, "ai")
        self.assertGreater(p.dropped, 0)
        self.assertTrue(p.graphics or p.scenes, "never captions only")
        self.assertGreater(p.filled, 0)

    def test_ai_scenes_kept_when_valid_and_claims_dropped(self):
        raw = {"emphasis": [], "graphics": [],
               "scenes": [{"from_word": 6, "to_word": 11, "icon": "pen", "headline": "Write it down"},
                          {"from_word": 25, "to_word": 28, "icon": "sleep", "headline": "Guaranteed cure"},
                          {"from_word": 12, "to_word": 17, "icon": "goal", "headline": "5000 goals"}],
               "topic": "Calm your busy mind", "post_caption": ""}
        p = brain.make_plan(self.edl, "clean_explainer", "dynamic", ai=lambda i: raw)
        heads = [s["headline"] for s in p.scenes]
        self.assertIn("Write it down", heads)
        self.assertNotIn("Guaranteed cure", heads)
        self.assertNotIn("5000 goals", heads, "numbers that were not said")
        self.assertEqual(p.topic, "Calm your busy mind")

    def test_ethics_guard_checks_headlines_and_topic(self):
        p = brain.make_plan(self.edl, "clean_explainer", "dynamic",
                            guard=lambda f: "sleep" not in json.dumps(f).lower())
        self.assertFalse(any("sleep" in s["headline"].lower() for s in p.scenes))

    def test_ai_gets_icon_words_and_notes(self):
        seen = {}
        brain.make_plan(self.edl, ai=lambda i: seen.update(i) or {}, notes="Show a pen when I say write")
        self.assertIn("pen", seen["icon_words"])
        self.assertEqual(seen["notes"], "Show a pen when I say write")
        self.assertGreaterEqual(seen["scenes_wanted"], 1)

    def test_stage_layouts_leave_the_hook_to_the_title(self):
        p = brain.make_plan(self.edl, "clean_explainer", "viral", stage=True)
        self.assertFalse({"title", "question", "keyword"} & {g["component"] for g in p.graphics})

    def test_scene_moves_down_when_captions_are_at_the_top(self):
        v = vibes.get("hype_punch")
        shot = [{"start": 1.0, "end": 3.0, "icon": "1f58a", "headline": "This pen"}]
        top = scenes.scene_events(shot, 1080, 1920, v, captions_top=True)[0]
        normal = scenes.scene_events(shot, 1080, 1920, v)[0]
        self.assertIn(f"\\pos(540,{int(1920 * scenes.LOW_HEADLINE_Y)})", top)
        self.assertIn(f"\\pos(540,{int(1920 * scenes.HEADLINE_Y)})", normal)

    def test_scene_events_and_title_skip_scene_time(self):
        v = vibes.get("noor")
        shots = [{"start": 2.0, "end": 4.0, "icon": "1f58a", "headline": "Write it down"}]
        ev = scenes.scene_events(shots, 1080, 1920, v)
        self.assertTrue(any("WRITE IT DOWN" in e for e in ev))
        st = vibes.stage_geometry(1080, 1920)
        title = scenes.title_events("Calm mind", 10.0, shots, st, 1080, v)
        starts = {e.split(",")[1] for e in title}
        self.assertEqual(starts, {"0:00:00.00", "0:00:04.00"}, "hidden while the scene covers the stage")
        self.assertTrue(any("Noto Sans Devanagari" in e for e in scenes.scene_events(
            [{**shots[0], "headline": "मन शांत"}], 1080, 1920, v)))


class CaptionStyleTests(unittest.TestCase):
    def test_the_six_app_styles_render(self):
        edl = plan(TALK, 9.0)
        for name in captions.APP_STYLES:
            text = captions.ass(edl, name, emphasis={3})
            self.assertIn("Dialogue:", text, name)
        self.assertIn("\\3c", captions.ass(edl, "bold"), "the word being said gets its own box colour")

    def test_emptied_words_are_not_shown(self):
        words = [W("Hello", 0.1, 0.4), W("there", 0.42, 0.6), W("friend.", 0.62, 1.0)]
        words = apply_corrections(words, {"1": EMPTY})
        text = captions.ass(plan(words, 2.0), "clean")
        self.assertIn("Hello friend.", text)


class SpellingCheckTests(unittest.TestCase):
    def setUp(self):
        self.words = [W(t, i, i + 0.5) for i, t in enumerate("Write it with a pain today. Then rest.".split())]

    def test_one_sentence_per_line_with_its_time(self):
        lines = transcript_lines(self.words)
        self.assertEqual([x["text"] for x in lines], ["Write it with a pain today.", "Then rest."])
        self.assertEqual(lines[1]["start"], 6)

    def test_editing_a_sentence_fixes_the_words_and_keeps_timing(self):
        fix = line_corrections(self.words, 0, 5, "Write it with a pen today.")
        self.assertEqual(fix, {"4": "pen"})
        more = apply_corrections(self.words, line_corrections(self.words, 0, 5, "Write it with a pen drive today."))
        self.assertEqual(more[4].text, "pen drive")
        self.assertEqual(more[4].start, 4)
        fewer = apply_corrections(self.words, line_corrections(self.words, 0, 5, "Write with pen today."))
        self.assertEqual(" ".join(w.text for w in fewer if w.text), "Write with pen today. Then rest.")
        self.assertEqual(len(fewer), len(self.words), "every word keeps its place in time")


class LanguageTests(unittest.TestCase):
    def test_hinglish_is_readable_roman_hindi(self):
        out = " ".join(translit.word(x) for x in "आप ज़्यादा सोचते हैं तो अपनी नींद खराब होती है।".split())
        self.assertEqual(out, "aap zyaada sochte hain to apni neend kharaab hoti hai.")
        self.assertEqual(translit.word("Hello"), "Hello")

    def test_listen_passes_hints_and_romanises_hinglish(self):
        class Hinted:
            def words(self, audio_path, language=None, hints=""):
                self.got = (language, hints)
                return [Word("नींद", 0, 1)]
        t = Hinted()
        out = listen(t, "a.wav", "hinglish", hints_for(["Meera", "pen"], None, "about writing"))
        self.assertEqual(t.got[0], "hi")
        self.assertIn("Meera, pen.", t.got[1])
        self.assertEqual(out[0].text, "neend")

        class Plain:
            def words(self, audio_path, language=None):
                return [Word("hi", 0, 1)]
        self.assertEqual(listen(Plain(), "a.wav", "en", "hint")[0].text, "hi", "old transcribers still work")


if __name__ == "__main__":
    unittest.main()


class SceneFilterTests(unittest.TestCase):
    """Live (FFmpeg 7.1, Debian 13) every reel with a scene failed: "[Parsed_fade_49] Frame size or format changed".
    The icon was resized every frame (scale eval=frame) and a fade came after it; 7.1 refuses frames whose size
    changes. The scene graph must keep every frame one size."""

    def test_icon_keeps_one_size_every_frame(self):
        from video.reel.layout import Output
        from video.reel.render import scene_filter
        g = scene_filter(0, "vh", 2, 3, {"start": 1.0, "end": 3.5, "icon": "x.png"}, Output("9:16", 1080, 1920))
        self.assertNotIn("eval=frame", g.split("overlay")[0], "no per-frame resize before the overlays")
        self.assertRegex(g, r"\[3:v\]format=rgba,scale=432:432")
        self.assertIn("fade=t=in:st=1.000", g)
        self.assertTrue(g.endswith("[si0]"))


class PolishTests(unittest.TestCase):
    """From the first live reel (19 Dec 2026): the end card's name was navy on navy and the button text dark on
    blue; captions were small with room to spare; the music bed was ~30 dB under the voice."""

    @staticmethod
    def _colours(lines):
        import re
        return [(m.group(2), m.group(1)) for ln in lines for m in [re.search(r"\\c&H00([0-9A-F]{6})\\.*\}([^}]*)$", ln)] if m]

    def test_end_card_text_is_readable_on_its_background(self):
        from video.reel.graphics import Brand, Place, contrast, end_card
        b = Brand(primary="1F2A44", accent="2F80ED", text="1F2A44")      # Clean Explainer's colours
        out = end_card({"name": "Saas Test Growth", "handle": "saas.test", "ask": "follow"}, 0, 3,
                       Place(1080, 1920, 540, 900, 900), b)

        def bgr(rgb):
            return rgb[4:6] + rgb[2:4] + rgb[0:2]
        texts = dict(self._colours(out))
        self.assertGreaterEqual(contrast(bgr(texts["Saas Test Growth"]), "1F2A44"), 4.5, "name on the card")
        self.assertGreaterEqual(contrast(bgr(texts["@saas.test"]), "1F2A44"), 4.5, "handle on the card")
        self.assertEqual(bgr(texts["Follow for more"]), "FFFFFF", "white on a saturated button (live: navy on blue)")
        yellow = end_card({"ask": "follow"}, 0, 3, Place(1080, 1920, 540, 900, 900),
                          Brand(primary="141414", accent="FFD60A", text="FFFFFF"))
        self.assertEqual(bgr(dict(self._colours(yellow))["Follow for more"]), "111111", "dark on a light button")

    def test_stage_captions_are_larger_and_shorter(self):
        from video.reel.pipeline import caption_look
        v = vibes.VIBES["clean_explainer"]
        base = captions.STYLES["clean"]
        st = caption_look("clean", v, on_stage=True)
        self.assertGreaterEqual(st.size, round(base.size * 1.4))
        self.assertLess(st.max_chars, base.max_chars, "bigger words, fewer per line: still one line")

    def test_music_bed_sits_under_the_voice_and_is_heard(self):
        # Owner, 24 Dec 2026: at -28 LUFS with hard ducking the music was almost silent on phones.
        import inspect
        from video.reel import finishing
        self.assertEqual(finishing.BED_LUFS, -22, "about 8 dB under the voice (-14)")
        self.assertEqual(finishing.MUSIC_LEVELS, {"low": -26, "medium": -22, "high": -19})
        self.assertIn("ratio=2.5", inspect.getsource(finishing.add_music), "gentle dip while speaking")
