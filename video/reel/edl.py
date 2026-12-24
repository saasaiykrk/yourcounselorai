"""The edit decision list (EDL): every cut is stored with its reason and can be switched off again.

Rules (video/docs/EDITORIAL_INTELLIGENCE_SPEC.md): pauses are trimmed but never inside a word; fillers are cut only
when recognised with confidence; any cut that removes a real word is marked `review` so the counsellor sees it.
The original video is never changed: the EDL only says which parts of it to play.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from .transcribe import Word

FILLERS = {"um", "umm", "uh", "uhh", "uhm", "er", "erm", "hmm", "mm", "mmm", "ah", "aah"}


@dataclass
class Settings:
    max_pause: float = 0.45       # pauses longer than this are shortened
    pad_after: float = 0.12       # keep this much after a word (no clipped consonants)
    pad_before: float = 0.08      # and this much before the next word
    lead_in: float = 0.15
    tail: float = 0.35
    filler_min_prob: float = 0.6
    retakes: bool = True
    min_keep: float = 0.06
    smart_pauses: bool = True     # pause length follows the meaning (see pause_target)


@dataclass
class Cut:
    start: float
    end: float
    kind: str                     # pause | filler | retake | head | tail
    words_removed: list[str] = field(default_factory=list)
    review: bool = False          # removes real words: shown to the counsellor
    applied: bool = True          # switch off to undo

    @property
    def length(self) -> float:
        return self.end - self.start


@dataclass
class EDL:
    source_duration: float
    words: list[Word]
    cuts: list[Cut]
    version: int = 1

    def keeps(self) -> list[tuple[float, float]]:
        """The parts of the source to play, in order (derived from the applied cuts)."""
        spans = sorted((max(0.0, c.start), min(self.source_duration, c.end)) for c in self.cuts if c.applied)
        merged: list[list[float]] = []
        for s, e in spans:
            if e <= s:
                continue
            if merged and s <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([s, e])
        keeps, t = [], 0.0
        for s, e in merged:
            if s - t >= 0.001:
                keeps.append((t, s))
            t = max(t, e)
        if self.source_duration - t >= 0.001:
            keeps.append((t, self.source_duration))
        return [(round(s, 3), round(e, 3)) for s, e in keeps if e - s >= Settings.min_keep]

    def output_duration(self) -> float:
        return round(sum(e - s for s, e in self.keeps()), 3)

    def to_output_time(self, t: float) -> float | None:
        """Where source time `t` lands in the edited video (None if it was cut)."""
        acc = 0.0
        for s, e in self.keeps():
            if s <= t <= e:
                return round(acc + (t - s), 3)
            acc += e - s
        return None

    def kept_words(self) -> list[tuple[Word, float, float]]:
        """Words that survive the edit, with their start/end in the edited video."""
        out = []
        for w in self.words:
            mid = (w.start + w.end) / 2
            if self.to_output_time(mid) is None:
                continue
            s = self.to_output_time(w.start)
            e = self.to_output_time(w.end)
            s = s if s is not None else self.to_output_time(mid)
            e = e if e is not None else self.to_output_time(mid)
            out.append((w, s, max(e, s + 0.05)))
        return out

    def to_json(self) -> dict:
        return {"version": self.version, "source_duration": self.source_duration,
                "words": [w.to_json() for w in self.words],
                "cuts": [asdict(c) for c in self.cuts], "keeps": self.keeps(),
                "output_duration": self.output_duration()}

    @classmethod
    def from_json(cls, d: dict) -> "EDL":
        return cls(source_duration=d["source_duration"], words=[Word(**w) for w in d["words"]],
                   cuts=[Cut(**c) for c in d["cuts"]], version=d.get("version", 1))


def norm(text: str) -> str:
    return re.sub(r"[^\w']+", "", text.lower(), flags=re.UNICODE)


def _stutter(a: Word, b: Word) -> bool:
    """A single repeated word is a stutter only if quick and not the capitalised start of a new sentence."""
    new_sentence = b.text[:1].isupper() and not a.text[:1].isupper()
    return b.start - a.end <= 0.6 and not new_sentence


def _retakes(words: list[Word]) -> list[tuple[int, int]]:
    """Immediate restarts: "I am the | I am the person" → the first "I am the" (indexes [a, b)).
    Conservative: the repeated run must follow straight on and be 1–6 words; single-word repeats only for
    stutters ("the the")."""
    found, i, n = [], 0, len(words)
    keys = [norm(w.text) for w in words]
    while i < n:
        hit = None
        for k in range(6, 0, -1):
            if (i + 2 * k <= n and all(keys[i + j] and keys[i + j] == keys[i + k + j] for j in range(k))
                    and not words[i + k - 1].text.rstrip().endswith((".", "?", "!"))   # not across sentences
                    and (k > 1 or _stutter(words[i], words[i + 1]))):
                hit = k
                break
        if hit:
            found.append((i, i + hit))
            i += hit
        else:
            i += 1
    return found


PAUSE_TARGETS = {"mid": 0.2, "comma": 0.25, "flow": 0.4, "topic": 0.7}   # seconds of pause kept
TOPIC_GAP = 1.6                   # a pause this long after a sentence: the speaker moved to a new point


def pause_kind(word: Word, gap: float) -> str:
    """How long a shortened pause should stay, from the punctuation the transcriber wrote (idea from an
    MIT-licensed editor the owner shared): inside a thought, after a comma, after a sentence, or a new point."""
    t = word.text.strip()
    if re.search(r"[.?!।]$", t):
        return "topic" if gap >= TOPIC_GAP else "flow"
    if re.search(r"[,;:–—-]$", t):
        return "comma"
    return "mid"


def plan(words: list[Word], duration: float, cfg: Settings | None = None) -> EDL:
    cfg = cfg or Settings()
    words = sorted((w for w in words if w.end > w.start), key=lambda w: w.start)
    cuts: list[Cut] = []
    if not words:
        return EDL(duration, [], [])

    drop: set[int] = set()
    if cfg.retakes:
        for a, b in _retakes(words):
            drop.update(range(a, b))
            cuts.append(Cut(words[a].start, words[b].start - cfg.pad_before, "retake",
                            [w.text for w in words[a:b]], review=True))
    for i, w in enumerate(words):
        if i not in drop and norm(w.text) in FILLERS and w.prob >= cfg.filler_min_prob:
            drop.add(i)
            prev_end = words[i - 1].end if i else w.start
            nxt = words[i + 1].start if i + 1 < len(words) else w.end
            cuts.append(Cut(max(prev_end + cfg.pad_after, w.start - 0.02),
                            min(nxt - cfg.pad_before, w.end + 0.02), "filler", [w.text]))

    # Pauses, head and tail are measured between neighbouring words of the full transcript, so switching a
    # filler or retake cut off brings back exactly that word and nothing else.
    if words[0].start - cfg.lead_in > 0.05:
        cuts.append(Cut(0.0, words[0].start - cfg.lead_in, "head"))
    if duration - (words[-1].end + cfg.tail) > 0.05:
        cuts.append(Cut(words[-1].end + cfg.tail, duration, "tail"))
    for a, b in zip(words, words[1:]):
        gap = b.start - a.end
        keep = PAUSE_TARGETS[pause_kind(a, gap)] if cfg.smart_pauses else cfg.pad_after + cfg.pad_before
        if gap > max(cfg.max_pause, keep + 0.05):
            share = cfg.pad_after / (cfg.pad_after + cfg.pad_before)
            s = a.end + max(cfg.pad_after, keep * share)
            e = b.start - max(cfg.pad_before, keep * (1 - share))
            # keep a natural breath: the shortened pause stays at least pad_after + pad_before long
            if e - s > 0.05:
                cuts.append(Cut(round(s, 3), round(e, 3), "pause"))
    for c in cuts:
        c.start, c.end = round(max(0.0, c.start), 3), round(min(duration, c.end), 3)
    cuts = [c for c in cuts if c.end > c.start]
    cuts.sort(key=lambda c: c.start)
    return EDL(duration, words, cuts)
