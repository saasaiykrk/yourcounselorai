"""Speech to words with timings. The engine depends only on the `Transcriber` shape, so the model can change."""
from __future__ import annotations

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


class Transcriber(Protocol):
    def words(self, audio_path: str, language: str | None = None) -> list[Word]: ...


# Caption language choice → the language Whisper listens for. Hinglish: Hindi speech, written in Roman letters.
WHISPER_LANGUAGE = {"en": "en", "hi": "hi", "hinglish": "hi", None: None}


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


def listen(transcriber, audio_path: str, language: str | None = None, hints: str = "") -> list[Word]:
    """Transcribe with the caption language and hints (hints only for transcribers that take them)."""
    import inspect
    lang = WHISPER_LANGUAGE.get(language, language)
    if hints and "hints" in inspect.signature(transcriber.words).parameters:
        words = transcriber.words(audio_path, language=lang, hints=hints)
    else:
        words = transcriber.words(audio_path, language=lang)
    if language == "hinglish":
        from .translit import words as romanise
        words = romanise(words)
    return words


class FasterWhisper:
    """Local, free transcription (faster-whisper, MIT; Whisper weights, MIT). Downloads the model on first use."""

    def __init__(self, model: str = "small", device: str = "cpu", compute_type: str = "int8"):
        self.model_name, self.device, self.compute_type = model, device, compute_type
        self._model = None

    def words(self, audio_path: str, language: str | None = None, hints: str = "") -> list[Word]:
        if self._model is None:
            from faster_whisper import WhisperModel  # heavy import, only when used
            self._model = WhisperModel(self.model_name, device=self.device, compute_type=self.compute_type)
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
