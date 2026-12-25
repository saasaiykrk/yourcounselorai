"""Speech to words with timings. The engine depends only on the `Transcriber` shape, so the model can change."""
from __future__ import annotations

import logging

from dataclasses import asdict, dataclass
from typing import Protocol


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float
    prob: float = 1.0

    def to_json(self) -> dict:
        return asdict(self)


LOG = logging.getLogger(__name__)


class Transcriber(Protocol):
    def words(self, audio_path: str, language: str | None = None) -> list[Word]: ...


# Caption language choice → the language Whisper listens for. Hinglish: Hindi speech, written in Roman letters.
# All 16 script languages (app/growth/languages.py; owner, 25 December 2026).
from app.growth.languages import ALL as _LANGS  # noqa: E402

WHISPER_LANGUAGE = {**{code: v[2] for code, v in _LANGS.items()}, None: None}


def hints_for(spellings: list[str] | None = None, script: str | None = None, notes: str | None = None) -> str:
    """Words to listen for: names and terms the counsellor typed, then their script or notes. Whisper reads it as
    the text that came before, so the right spellings ("pen", not "pain") become more likely."""
    parts = []
    if spellings:
        parts.append(", ".join(s.strip() for s in spellings if s.strip()) + ".")
    for extra in (script, notes):
        if extra and extra.strip():
            parts.append(" ".join(extra.split())[:400])
    return " ".join(parts)[:700]


NO_SPEECH = ("We couldn't hear any speech in this video, so no captions could be made. Check that the sound is "
             "on and you are speaking clearly, then try again. No credit was used.")
FALLBACK_LANGUAGES = ("en", "hi")


def _seconds(audio_path: str) -> float:
    try:
        import wave
        with wave.open(audio_path) as f:
            return f.getnframes() / float(f.getframerate())
    except Exception:                 # not a WAV we can read: assume a short clip, so the check stays lenient
        return 0.0


def _few(words: list[Word], seconds: float) -> bool:
    """Far fewer words than people speak (about 2 a second); half a word a second, or none at all."""
    return len(words) < max(1, 0.5 * seconds)


def listen(transcriber, audio_path: str, language: str | None = None, hints: str = "") -> list[Word]:
    """Transcribe with the caption language and hints (hints only for transcribers that take them).

    Owner, 25 Dec 2026: a counsellor's English video got no captions. Whisper guessed Hindi (Indian accent) and
    heard 0 words; as English it heard 217. So when far too few words come back, listen again without hints and
    in English and Hindi, and keep the fullest result. If there is still nothing, stop with a clear message
    (MediaError: the credit is given back) rather than make a reel without captions."""
    import inspect

    from .media import MediaError
    takes_hints = "hints" in inspect.signature(transcriber.words).parameters

    def once(lang, with_hints):
        if with_hints and hints and takes_hints:
            return transcriber.words(audio_path, language=lang, hints=hints)
        return transcriber.words(audio_path, language=lang)

    lang = WHISPER_LANGUAGE.get(language, language)
    words = once(lang, True)
    seconds = _seconds(audio_path)
    if _few(words, seconds):
        tries = [(lang, False)] if hints and takes_hints else []
        tries += [(x, False) for x in FALLBACK_LANGUAGES if x != lang]
        for x, h in tries:
            again = once(x, h)
            LOG.info("speech retry (%s, hints=%s): %s words, was %s", x, h, len(again), len(words))
            if len(again) > len(words):
                words = again
            if not _few(words, seconds):
                break
    if not words and seconds >= 2:
        raise MediaError(NO_SPEECH)
    if language == "hinglish":
        from .translit import words as romanise
        words = romanise(words)
    return words


# The exact model files we tested (Hugging Face commit), so the speech model can never change underneath us.
WHISPER_REVISIONS = {"small": "536b0662742c02347bc0e980a01041f333bce120"}


class FasterWhisper:
    """Local, free transcription (faster-whisper, MIT; Whisper weights, MIT). The worker image holds the model
    (video/Dockerfile downloads it once at build), so reels never contact Hugging Face."""

    def __init__(self, model: str = "small", device: str = "cpu", compute_type: str = "int8",
                 revision: str | None = None):
        import os
        self.model_name, self.device, self.compute_type = model, device, compute_type
        self.revision = revision or os.environ.get("REEL_WHISPER_REVISION") or WHISPER_REVISIONS.get(model)
        self._model = None

    def words(self, audio_path: str, language: str | None = None, hints: str = "") -> list[Word]:
        if self._model is None:
            from faster_whisper import WhisperModel  # heavy import, only when used
            self._model = WhisperModel(self.model_name, device=self.device, compute_type=self.compute_type,
                                       revision=self.revision)
        segments, _info = self._model.transcribe(audio_path, language=language, word_timestamps=True,
                                                 vad_filter=False, condition_on_previous_text=False,
                                                 initial_prompt=hints or None)
        out: list[Word] = []
        for seg in segments:
            for w in seg.words or []:
                text = w.word.strip()
                if text:
                    out.append(Word(text, round(float(w.start), 3), round(float(w.end), 3),
                                    round(float(w.probability), 3)))
        return out
