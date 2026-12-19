"""Script alignment and spelling (handover §7.1). The recorded speech stays the truth for timing; the script only
reports differences, and spellings change only when the counsellor asked (names list or their own corrections)."""
from __future__ import annotations

import difflib
import re

from .edl import norm
from .transcribe import Word


def compare(words: list[Word], script: str) -> dict:
    """Missing, added and changed passages between what was said and the script (counts plus short excerpts)."""
    said = [norm(w.text) for w in words if norm(w.text)]
    wrote_raw = [t for t in re.split(r"\s+", script) if norm(t)]
    wrote = [norm(t) for t in wrote_raw]
    sm = difflib.SequenceMatcher(a=wrote, b=said, autojunk=False)
    missing, added, changed = [], [], []
    for op, a1, a2, b1, b2 in sm.get_opcodes():
        if op == "delete":
            missing.append(" ".join(wrote_raw[a1:a2])[:80])
        elif op == "insert":
            added.append(" ".join(said[b1:b2])[:80])
        elif op == "replace":
            changed.append({"script": " ".join(wrote_raw[a1:a2])[:80], "said": " ".join(said[b1:b2])[:80]})
    return {"match": round(sm.ratio(), 3), "missing": missing[:20], "added": added[:20], "changed": changed[:20]}


def _keep_punct(original: str, new: str) -> str:
    lead = re.match(r"^\W*", original).group(0)
    tail = re.search(r"\W*$", original).group(0)
    return lead + new.strip() + tail


def apply_spellings(words: list[Word], spellings: list[str]) -> tuple[list[Word], int]:
    """Names and terms the counsellor listed ("Dr. Meera", "CBT"): a heard word that is clearly the same word
    (same first letter, ≥ 80% similar) takes the listed spelling. Timing is untouched."""
    targets = {norm(s): s.strip() for s in spellings if norm(s) and " " not in s.strip()}
    out, n = [], 0
    for w in words:
        k = norm(w.text)
        best = None
        for t, spelled in targets.items():
            if k and k[0] == t[0] and k != t and difflib.SequenceMatcher(a=k, b=t).ratio() >= 0.8:
                best = spelled
        if best is None and k in targets and w.text.strip(".,!?;:") != targets[k]:
            best = targets[k]                                   # same word, different case: use their spelling
        if best:
            out.append(Word(_keep_punct(w.text, best), w.start, w.end, w.prob))
            n += 1
        else:
            out.append(w)
    return out, n


def apply_corrections(words: list[Word], corrections: dict) -> list[Word]:
    """The counsellor's own fixes from the spelling-check screen: {word index: new text}. One word stays one word
    (its timing), so captions stay in sync."""
    out = list(words)
    for k, text in (corrections or {}).items():
        i = int(k)
        if 0 <= i < len(out) and isinstance(text, str) and text.strip() and len(text) <= 40:
            w = out[i]
            out[i] = Word(text.strip(), w.start, w.end, w.prob)
    return out
