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


EMPTY = "\u2063"          # a line edit removed this word: its sound stays, nothing is shown


def apply_corrections(words: list[Word], corrections: dict) -> list[Word]:
    """The counsellor's own fixes from the spelling-check screen: {word index: new text}. One word stays one word
    (its timing), so captions stay in sync."""
    out = list(words)
    for k, text in (corrections or {}).items():
        i = int(k)
        if 0 <= i < len(out) and isinstance(text, str) and len(text) <= 40 and (text.strip() or text == EMPTY):
            w = out[i]
            out[i] = Word("" if text == EMPTY else text.strip(), w.start, w.end, w.prob)
    return out


def transcript_lines(words: list[Word]) -> list[dict]:
    """What we heard, one sentence per line with its time, for the spelling check."""
    out, cur = [], []
    for i, w in enumerate(words):
        if cur and w.start - words[cur[-1]].end > 0.7:
            out.append(cur)
            cur = []
        cur.append(i)
        if w.text.rstrip()[-1:] in ".?!।" or len(cur) >= 18:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [{"from": c[0], "to": c[-1], "start": words[c[0]].start, "end": words[c[-1]].end,
             "text": " ".join(words[i].text for i in c if words[i].text)} for c in out]


def line_corrections(words: list[Word], first: int, last: int, text: str) -> dict[str, str]:
    """A corrected sentence → word fixes, keeping each word's timing. Changed words are matched up in order; when
    the new sentence has more words, the extras join the nearest word ("pen drive"); when it has fewer, the
    leftover words become empty (their sound stays, nothing is shown)."""
    old = [words[i].text for i in range(first, last + 1)]
    new = text.split()
    out: dict[str, str] = {}
    sm = difflib.SequenceMatcher(a=[norm(x) for x in old], b=[norm(x) for x in new], autojunk=False)
    for tag, a0, a1, b0, b1 in sm.get_opcodes():
        if tag == "equal":
            for k in range(a1 - a0):
                if old[a0 + k] != new[b0 + k]:                    # same word, new capitals or punctuation
                    out[str(first + a0 + k)] = new[b0 + k]
            continue
        na, nb = a1 - a0, b1 - b0
        if na == 0:                                               # inserted words join the word before
            j = first + max(0, a0 - 1)
            base = out.get(str(j), words[j].text)
            extra = " ".join(new[b0:b1])
            out[str(j)] = (f"{base} {extra}" if a0 else f"{extra} {base}")[:40]
            continue
        for k in range(na):                                       # share the new words over the old ones
            lo, hi = b0 + k * nb // na, b0 + (k + 1) * nb // na
            out[str(first + a0 + k)] = " ".join(new[lo:hi])[:40] or EMPTY
    return out

