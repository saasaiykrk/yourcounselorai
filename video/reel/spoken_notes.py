"""Spoken filming notes (owner, 24 December 2026; idea from an MIT-licensed local editor the owner shared).

While recording, the counsellor can say an instruction to the editor; plain code finds it in the transcript (no AI,
no tokens), follows it, and always removes the instruction itself from the video:

  "Editor, cut that" / "Editor, delete that" / "Editor, hatao"   the sentence just said is removed (shown for review)
  "Editor, zoom in" / "Editor, zoom karo"                         a slow zoom on what is said next
  "Editor, music off" ... "Editor, music on"                      no music between the two (10 s without "on")

"Editor" must start a sentence and be followed by one of these within two words, so "my editor said" is left
alone.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .edl import EDL, Cut, Settings
from .editlist import _same, key

TRIGGER = key("editor")
CUT = {key(w) for w in ("cut", "delete", "remove", "hata", "hatao", "hataao", "kaat", "kaato", "kato", "redo")}
ZOOM = {key("zoom")}
MUSIC = {key(w) for w in ("music", "gaana", "gana", "song")}
OFF = {key(w) for w in ("off", "stop", "band", "bandh", "no", "nahi", "mute")}
ON = {key(w) for w in ("on", "start", "back", "chalu", "wapas")}
SENTENCE_END = re.compile(r"[.?!।]$")
MAX_WORDS = 6                    # an instruction is short
QUIET_DEFAULT = 10.0             # "music off" without "music on"
ZOOM_SECONDS = (3.0, 6.0)        # a slow zoom lasts until the sentence ends, within these


@dataclass
class Note:
    kind: str                    # cut | zoom | music_off | music_on
    first: int                   # word indexes of the instruction ("Editor" ... last word)
    last: int


def _hit(token: str, group: set[str]) -> bool:
    return key(token) in group                    # exact: "karo" must not read as "kaato"


def find(words: list) -> list[Note]:
    """Instructions in the transcript, in order."""
    out: list[Note] = []
    i = 0
    while i < len(words):
        starts = i == 0 or SENTENCE_END.search(words[i - 1].text.strip()) or words[i].start - words[i - 1].end >= 0.3
        if not (starts and key(words[i].text) and _same(key(words[i].text), TRIGGER)):
            i += 1                                # "my editor said": not an instruction
            continue
        end = i
        for j in range(i + 1, min(len(words), i + 1 + MAX_WORDS)):
            end = j
            if SENTENCE_END.search(words[j].text.strip()) or (j + 1 < len(words)
                                                              and words[j + 1].start - words[j].end > 0.5):
                break
        head = words[i + 1:min(end, i + 2) + 1]               # the action comes first ("Editor, please cut")
        rest = words[i + 1:end + 1]
        kind = None
        if any(_hit(w.text, CUT) for w in head):
            kind = "cut"
        elif any(_hit(w.text, ZOOM) for w in head):
            kind = "zoom"
        elif any(_hit(w.text, MUSIC) for w in head):
            kind = "music_on" if any(_hit(w.text, ON) for w in rest) else (
                "music_off" if any(_hit(w.text, OFF) for w in rest) else None)
        if kind:
            out.append(Note(kind, i, end))
            i = end + 1
        else:
            i += 1
    return out


@dataclass
class Applied:
    zooms: list[tuple[float, float]]           # source time
    quiet: list[tuple[float, float]]           # source time
    report: dict


def apply(edl: EDL, notes: list[Note], cfg: Settings | None = None) -> Applied:
    """Adds the cuts to `edl` (the instruction, and for "cut that" the sentence before it); returns zooms and
    music-free stretches in source time."""
    cfg = cfg or Settings()
    w = edl.words
    zooms, quiet, counts = [], [], {}
    off_at: float | None = None
    for n in notes:
        counts[n.kind] = counts.get(n.kind, 0) + 1
        before = w[n.first - 1].end + cfg.pad_after if n.first else 0.0
        after = w[n.last + 1].start - cfg.pad_before if n.last + 1 < len(w) else edl.source_duration
        start = min(w[n.first].start - 0.02, max(before, w[n.first].start - 0.3))
        edl.cuts.append(Cut(round(max(0.0, start), 3), round(max(w[n.last].end + 0.02, after), 3), "note",
                            [x.text for x in w[n.first:n.last + 1]]))
        if n.kind == "cut" and n.first:
            k = n.first - 1                       # back to the start of the sentence just said
            while k > 0 and not SENTENCE_END.search(w[k - 1].text.strip()) and w[k].start - w[k - 1].end < 1.0:
                k -= 1
            s = w[k - 1].end + cfg.pad_after if k else 0.0
            edl.cuts.append(Cut(round(max(s, w[k].start - 0.3), 3), round(w[n.first].start, 3), "note_cut",
                                [x.text for x in w[k:n.first]], review=True))
        nxt = n.last + 1
        if n.kind == "zoom" and nxt < len(w):
            e = nxt
            while e + 1 < len(w) and not SENTENCE_END.search(w[e].text.strip()):
                e += 1
            a = w[nxt].start
            zooms.append((a, min(a + ZOOM_SECONDS[1], max(a + ZOOM_SECONDS[0], w[e].end))))
        if n.kind == "music_off":
            off_at = w[nxt].start if nxt < len(w) else edl.source_duration
        if n.kind == "music_on" and off_at is not None:
            quiet.append((off_at, w[n.first].start))
            off_at = None
    if off_at is not None:
        quiet.append((off_at, off_at + QUIET_DEFAULT))
    edl.cuts.sort(key=lambda c: c.start)
    return Applied(zooms, quiet, {"notes": counts, "ai_tokens": 0})


def to_output(edl: EDL, spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Source-time stretches as output-time stretches (the parts that survived the edit)."""
    out = []
    for a, b in spans:
        pts = [t for t in (edl.to_output_time(x) for x in (a, b)) if t is not None]
        if not pts:
            continue
        s = edl.to_output_time(a)
        e = edl.to_output_time(b)
        s = s if s is not None else min(pts)
        e = e if e is not None else s + (b - a)
        if e - s > 0.3:
            out.append((round(s, 2), round(min(e, edl.output_duration()), 2)))
    return out
