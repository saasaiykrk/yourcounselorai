"""Owner, 25 Dec 2026: an English video by an Indian speaker got no captions. Whisper guessed Hindi and heard 0
words; told English, it heard 217. These tests copy that behaviour with a fake transcriber."""
import tempfile
import unittest
import wave
from pathlib import Path

from video.reel.media import MediaError
from video.reel.transcribe import NO_SPEECH, Word, listen

SPOKEN = [Word(f"w{i}", i * 0.4, i * 0.4 + 0.3) for i in range(120)]       # a minute of English


def wav(seconds: float) -> str:
    path = Path(tempfile.mkdtemp()) / "speech.wav"
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(16000)
        f.writeframes(b"\0\0" * int(16000 * seconds))
    return str(path)


class GuessesHindi:
    """Hears nothing unless told the language really spoken (like Whisper on the owner's video)."""

    def __init__(self, spoken="en", words=SPOKEN, hints_break=False):
        self.spoken, self.said, self.hints_break, self.calls = spoken, words, hints_break, []

    def words(self, audio_path, language=None, hints=""):
        self.calls.append((language, bool(hints)))
        if self.hints_break and hints:
            return []
        return list(self.said) if language == self.spoken else []


class ListenTests(unittest.TestCase):
    def test_wrong_language_guess_is_retried_in_english(self):
        t = GuessesHindi("en")
        words = listen(t, wav(60))
        self.assertEqual(len(words), 120, "captions are made from the English words")
        self.assertEqual([c[0] for c in t.calls], [None, "en"], "stops once enough words are heard")

    def test_hindi_speech_is_found_when_auto_fails(self):
        t = GuessesHindi("hi")
        self.assertEqual(len(listen(t, wav(60))), 120)
        self.assertEqual([c[0] for c in t.calls], [None, "en", "hi"])

    def test_chosen_language_wrong_falls_back(self):
        t = GuessesHindi("en")
        self.assertEqual(len(listen(t, wav(60), language="hi")), 120, "Hindi chosen, English spoken")

    def test_hints_that_hide_the_speech_are_dropped(self):
        t = GuessesHindi("en", hints_break=True)
        words = listen(t, wav(60), language="en", hints="Meera. My script about sleep.")
        self.assertEqual(len(words), 120)
        self.assertEqual(t.calls[:2], [("en", True), ("en", False)])

    def test_enough_words_first_time_means_no_retry(self):
        t = GuessesHindi("en")
        listen(t, wav(60), language="en")
        self.assertEqual(len(t.calls), 1, "no extra cost for normal videos")

    def test_no_speech_at_all_stops_with_a_clear_message(self):
        t = GuessesHindi("ta")                         # a language none of the tries uses: nothing is heard
        with self.assertRaises(MediaError) as e:
            listen(t, wav(30))
        self.assertEqual(str(e.exception), NO_SPEECH)
        self.assertIn("No credit was used", NO_SPEECH)

    def test_a_very_short_clip_is_not_rejected(self):
        self.assertEqual(listen(GuessesHindi("ta"), wav(1)), [])


if __name__ == "__main__":
    unittest.main()
