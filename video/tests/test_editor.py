"""Phases 2–4: footage analysis, output shapes and framing, script alignment, caption styles, graphics, the AI
editor brain and its safety checks. Run: python -m unittest discover -s video/tests -t . -v"""
import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from video.reel import brain, captions, graphics
from video.reel.align import apply_corrections, apply_spellings, compare
from video.reel.analyze import Analysis, Face, classify, shot_size
from video.reel.edl import EDL, plan
from video.reel.layout import Output, output_for, plan_frame, zones
from video.reel.media import Media
from video.reel.transcribe import Word
from video.tests.test_reel import SPEECH, FakeTranscriber, make_clip


def W(t, s, e):
    return Word(t, s, e, 0.95)


TALK = [W("Why", 0.2, 0.4), W("do", 0.45, 0.6), W("we", 0.65, 0.8), W("overthink?", 0.85, 1.4),
        W("First,", 2.0, 2.3), W("notice", 2.4, 2.8), W("the", 2.85, 2.95), W("thought.", 3.0, 3.5),
        W("Second,", 4.0, 4.4), W("breathe", 4.5, 4.9), W("slowly.", 5.0, 5.6),
        W("Eighty", 6.0, 6.4), W("percent", 6.45, 6.9), W("of", 6.95, 7.05), W("worries", 7.1, 7.6),
        W("never", 7.65, 7.9), W("happen.", 7.95, 8.5)]
FACE_LEFT = Analysis("camera", 0.45, 0.9, 1, Face(0.3, 0.4, 0.3), "medium_close_up", "left", "right", 120, 120)


def m(w, h, d=30.0):
    return Media(d, w, h, 30, True, 0)


class AnalysisTests(unittest.TestCase):
    def test_classification_is_a_guess_with_confidence(self):
        self.assertEqual(classify(m(1080, 1920), {"com.apple.quicktime.make": "Apple"}, 0.9, Face(.5, .4, .35))[0],
                         "mobile_selfie")
        self.assertEqual(classify(m(1080, 1920), {"com.android.version": "14"}, 0.9, Face(.5, .4, .15))[0],
                         "mobile_rear")
        self.assertEqual(classify(m(1920, 1080), {}, 0.0, None)[0], "screen_recording")
        self.assertEqual(classify(m(1280, 720), {}, 0.9, Face(.5, .4, .2))[0], "webcam")
        src, conf = classify(m(1000, 700), {}, 0.9, Face(.5, .4, .2))
        self.assertEqual(src, "unknown")
        self.assertLess(conf, 0.5)

    def test_shot_sizes(self):
        self.assertEqual([shot_size(Face(.5, .4, h)) for h in (0.5, 0.3, 0.15, 0.05)],
                         ["close_up", "medium_close_up", "medium", "wide"])
        self.assertEqual(shot_size(None), "no_person")

    @unittest.skipUnless(shutil.which("ffmpeg") and importlib.util.find_spec("cv2"), "needs ffmpeg + opencv")
    def test_analyse_a_real_file(self):
        from video.reel.analyze import analyze
        from video.reel.media import probe
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        make_clip(tmp / "c.mp4", SPEECH, 6.0)
        a = analyze(tmp / "c.mp4", probe(tmp / "c.mp4"))
        self.assertIn(a.source, ("screen_recording", "unknown", "webcam"))
        self.assertIn("low_resolution", a.warnings)
        self.assertGreater(a.sharpness, 0)
        json.dumps(a.to_json())


class LayoutTests(unittest.TestCase):
    def test_original_shape_is_kept_by_default(self):
        self.assertEqual((output_for(None, m(3840, 2160)).w, output_for(None, m(3840, 2160)).h), (1920, 1080))
        self.assertEqual(output_for("original", m(720, 1280)).h, 1280)
        self.assertEqual(output_for("4:5", m(1920, 1080)).h, 1350)
        with self.assertRaises(ValueError):
            output_for("2:1", m(100, 100))

    def test_face_aware_crop_when_sharp_enough(self):
        f = plan_frame(m(3840, 2160), FACE_LEFT, Output("9:16", 1080, 1920))
        self.assertEqual(f.mode, "crop")
        self.assertLess(f.crop_x, 3840 * 0.3)                      # crop follows the face on the left
        self.assertTrue(0.2 < f.face_cx < 0.8)

    def test_blur_fill_when_crop_would_be_soft_or_no_face(self):
        self.assertEqual(plan_frame(m(640, 360), FACE_LEFT, Output("9:16", 1080, 1920)).mode, "blur_fill")
        self.assertEqual(plan_frame(m(1920, 1080), None, Output("9:16", 1080, 1920)).mode, "blur_fill")
        self.assertEqual(plan_frame(m(1920, 1080), FACE_LEFT, Output("16:9", 1920, 1080)).mode, "fit")

    def test_zoom_in_on_me_crops_even_low_resolution(self):
        f = plan_frame(m(640, 360), FACE_LEFT, Output("9:16", 1080, 1920), "zoom")
        self.assertEqual(f.mode, "crop")
        self.assertLess(f.crop_x, 640 * 0.3)
        self.assertEqual(plan_frame(m(640, 360), None, Output("9:16", 1080, 1920), "zoom").mode, "crop",
                         "no face: centre crop")
        self.assertEqual(plan_frame(m(3840, 2160), FACE_LEFT, Output("9:16", 1080, 1920), "fit").mode, "blur_fill")

    def test_graphics_go_opposite_the_speaker(self):
        out = Output("16:9", 1920, 1080)
        z = zones(out, plan_frame(m(1920, 1080), FACE_LEFT, out))
        self.assertGreater(z.graphic_x, 1920 / 2)


    def test_the_counsellor_places_the_captions(self):
        # Owner, 26 Dec 2026: Caption position: auto, bottom, middle or top; graphics move out of the way.
        from video.reel.layout import place_captions
        out = Output("9:16", 1080, 1920)
        z = zones(out, plan_frame(m(1080, 1920), FACE_LEFT, out))
        self.assertEqual(place_captions(z, out, "auto"), z)
        bottom, middle, top = (place_captions(z, out, p) for p in ("bottom", "middle", "top"))
        self.assertEqual((bottom.caption_y, bottom.captions_top), (int(1920 * 0.24), False))
        self.assertEqual((middle.caption_y, middle.captions_top), (int(1920 * 0.46), False))
        self.assertEqual((top.caption_y, top.captions_top), (int(1920 * 0.16), True))
        for p, zz in (("bottom", bottom), ("middle", middle), ("top", top)):
            lo, hi = {"bottom": (0.60, 1.0), "middle": (0.38, 0.64), "top": (0.0, 0.32)}[p]
            self.assertFalse(lo * 1920 <= zz.graphic_y <= hi * 1920, f"{p}: no graphic on the captions")
        self.assertEqual(place_captions(z, out, "top", stage=object()), z, "the stage look keeps its places")
        wide = Output("16:9", 1920, 1080)
        zw = zones(wide, plan_frame(m(1920, 1080), FACE_LEFT, wide))
        self.assertTrue(place_captions(zw, wide, "top").captions_top)


class AlignTests(unittest.TestCase):
    def test_script_differences_are_reported_not_applied(self):
        r = compare(TALK, "Why do we overthink? First, notice the thought. Third, breathe slowly.")
        self.assertTrue(r["changed"] or r["missing"] or r["added"])
        self.assertLess(r["match"], 1.0)

    def test_listed_spellings_and_own_corrections(self):
        words, n = apply_spellings([W("meera,", 0, 1), W("doctor", 1, 2)], ["Meera"])
        self.assertEqual((words[0].text, n), ("Meera,", 1))
        fixed = apply_corrections(words, {"1": "Dr."})
        self.assertEqual((fixed[1].text, fixed[1].start), ("Dr.", 1))
        self.assertEqual(apply_corrections(words, {"9": "x", "0": ""})[0].text, "Meera,")


class CaptionStyleTests(unittest.TestCase):
    def test_every_style_renders_for_every_shape(self):
        edl = plan(TALK, 9.0)
        for name in captions.STYLES:
            for size in ((1080, 1920), (1920, 1080), (1080, 1080)):
                text = captions.ass(edl, name, size=size, emphasis={3})
                self.assertIn(f"PlayResX: {size[0]}", text)
                self.assertGreater(text.count("Dialogue:"), 2, name)

    def test_hindi_switches_font(self):
        edl = plan([W("नमस्ते", 0.2, 0.8), W("दोस्तों", 0.9, 1.5)], 2.0)
        self.assertIn("Noto Sans Devanagari", captions.ass(edl, "highlight"))


class GraphicsTests(unittest.TestCase):
    def test_every_component_renders(self):
        pl = graphics.Place(1080, 1920, 540, 1100, 900)
        props = {"title": {"text": "Why overthink"}, "keyword": {"text": "breathe"},
                 "counter": {"value": 80, "label": "worries"}, "steps": {"items": ["notice", "breathe"]},
                 "comparison": {"left": "react", "right": "respond"}, "quote": {"text": "notice the thought"},
                 "question": {"text": "Why do we overthink?"}, "definition": {"term": "rumination", "meaning": "x"},
                 "progress": {"value": 80}, "callout": {"text": "notice"},
                 "lower_third": {"name": "Dr. A", "role": "Psychologist"},
                 "end_card": {"name": "Dr. A", "handle": "dr.a", "ask": "comment"}}
        for comp, p in props.items():
            ev = graphics.COMPONENTS[comp](p, 1.0, 3.0, pl, graphics.Brand())
            self.assertTrue(ev and all(e.startswith("Dialogue:") for e in ev), comp)


class BrainTests(unittest.TestCase):
    def setUp(self):
        self.edl = plan(TALK, 9.0)

    def comps(self, p):
        return [g["component"] for g in p.graphics]

    def test_rule_plan_finds_question_number_and_list(self):
        p = brain.make_plan(self.edl, "dynamic_viral", "dynamic")
        self.assertIn("question", self.comps(p))
        self.assertIn("steps", self.comps(p))
        self.assertTrue({"progress", "counter"} & set(self.comps(p)))
        self.assertTrue(p.emphasis)
        self.assertGreater(p.punch, 1.0)

    def test_natural_is_calmer_and_calm_presets_do_not_punch_in(self):
        self.assertEqual(brain.make_plan(self.edl, "calm_counsellor", "viral").punch, 1.0)
        nat = brain.make_plan(self.edl, "dynamic_viral", "natural")
        self.assertNotIn("title", self.comps(nat))

    def test_ai_text_must_be_spoken_and_numbers_said(self):
        raw = {"emphasis": [3, 99],
               "graphics": [{"component": "keyword", "from_word": 5, "to_word": 5, "props": {"text": "notice"}},
                            {"component": "keyword", "from_word": 5, "to_word": 5,
                             "props": {"text": "guaranteed results"}},
                            {"component": "counter", "from_word": 11, "to_word": 12,
                             "props": {"value": 5000, "label": "worries"}},
                            {"component": "comparison", "from_word": 1, "to_word": 2,
                             "props": {"left": "we", "right": "do"}}],
               "post_caption": "Notice the thought."}
        p = brain.make_plan(self.edl, "clean_expert", "viral", ai=lambda inputs: raw)
        self.assertEqual(p.source, "ai")
        self.assertEqual([g["props"].get("text") for g in p.graphics], ["notice"])
        self.assertEqual(p.dropped, 3, "invented text, unsaid number, component not in preset")
        self.assertEqual(p.emphasis, {3})

    def test_ai_failure_falls_back_to_rules(self):
        def broken(inputs):
            raise RuntimeError("model down")
        self.assertEqual(brain.make_plan(self.edl, ai=broken).source, "rules")

    def test_ethics_guard_drops_blocked_text(self):
        p = brain.make_plan(self.edl, "dynamic_viral", "viral", guard=lambda f: "overthink" not in json.dumps(f))
        self.assertNotIn("question", self.comps(p))
        self.assertGreater(p.dropped, 0)

    def test_ai_is_given_word_indexes_not_times(self):
        seen = {}
        brain.make_plan(self.edl, ai=lambda inputs: seen.update(inputs) or {})
        self.assertEqual(seen["words"][0], [0, "Why"])
        self.assertNotIn("start", json.dumps(seen))

    def test_timed_graphics_and_end_card(self):
        p = brain.make_plan(self.edl, "dynamic_viral", "dynamic")
        items = brain.timed_graphics(p, self.edl, {"ask": "follow", "handle": "x"})
        self.assertEqual(items[-1]["component"], "end_card")
        dur = self.edl.output_duration()
        self.assertAlmostEqual(items[-1]["start"], dur, places=1, msg="the end card follows the last word")
        for it in items[:-1]:
            self.assertLessEqual(it["end"], dur + 0.01)
            self.assertGreaterEqual(it["end"] - it["start"], 1.0)


@unittest.skipUnless(shutil.which("ffmpeg") and importlib.util.find_spec("cv2"), "needs ffmpeg + opencv")
class ShapesEndToEnd(unittest.TestCase):
    def test_landscape_kept_landscape_and_square_option(self):
        from video.reel.pipeline import run
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        make_clip(tmp / "raw.mp4", TALK, 9.0, "1280x720")
        for shape, size in ((None, "1280x720"), ("1:1", "1080x1080")):
            r = run(tmp / "raw.mp4", tmp / f"job{shape}", FakeTranscriber(TALK), shape=shape,
                    preset="dynamic_viral", intensity="viral", end_card={"ask": "comment", "handle": "dr.a"},
                    script="Why do we overthink? First, notice the thought.")
            self.assertTrue(r["quality"]["passed"], r["quality"])
            self.assertEqual(r["quality"]["size"], size)
            self.assertIn("end_card", r["steps"]["plan"]["graphics"])
            self.assertIn("script_check", r["steps"]["transcribe"])


if __name__ == "__main__":
    unittest.main()
