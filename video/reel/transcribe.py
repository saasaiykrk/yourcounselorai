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


class FasterWhisper:
    """Local, free transcription (faster-whisper, MIT; Whisper weights, MIT). Downloads the model on first use."""

    def __init__(self, model: str = "small", device: str = "cpu", compute_type: str = "int8"):
        self.model_name, self.device, self.compute_type = model, device, compute_type
        self._model = None

    def words(self, audio_path: str, language: str | None = None) -> list[Word]:
        if self._model is None:
            from faster_whisper import WhisperModel  # heavy import, only when used
            self._model = WhisperModel(self.model_name, device=self.device, compute_type=self.compute_type)
        segments, _info = self._model.transcribe(audio_path, language=language, word_timestamps=True,
                                                 vad_filter=False, condition_on_previous_text=False)
        out: list[Word] = []
        for seg in segments:
            for w in seg.words or []:
                text = w.word.strip()
                if text:
                    out.append(Word(text, round(float(w.start), 3), round(float(w.end), 3),
                                    round(float(w.probability), 3)))
        return out
