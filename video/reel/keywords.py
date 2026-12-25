"""Key words only captions (owner, 25 Dec 2026): show only the important words, such as the topic or "success",
instead of every word. Plain rules, no AI: the same rules and word lists as the owner's video kit
(important_words.dart), checked against its answers in tests/keyword_golden.json. English, Hindi and Hinglish."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

LINK = {"of", "ka", "ki", "ke", "का", "की", "के"}
PHRASE_END = tuple(".,?!।—")


@lru_cache(maxsize=1)
def lists() -> tuple[frozenset, frozenset]:
    d = json.loads((Path(__file__).parent / "data" / "keyword_lists.json").read_text(encoding="utf-8"))
    return frozenset(d["stop"]), frozenset(d["loose"])


def _keep(c: str) -> bool:
    o = ord(c)
    return c.isalnum() or c in "_'" or 0x0900 <= o <= 0x0963 or 0x0966 <= o <= 0x097F


def normalise(w: str) -> str:
    t = "".join(c for c in w.lower().replace("\u093c", "") if _keep(c))
    return t.strip("'_")


def _phrases(texts: list[str], norm: list[str], stop) -> list[tuple[int, int, float]]:
    freq: dict[str, int] = {}
    for t in norm:
        freq[t] = freq.get(t, 0) + 1
    out, i, n = [], 0, len(texts)
    while i < n:
        t = norm[i]
        if not t or (t in stop and not t.isdecimal()):
            i += 1
            continue
        j = i
        while j + 1 < n and j - i < 3 and not texts[j].endswith(PHRASE_END):
            nx = norm[j + 1]
            if nx and nx not in stop:
                j += 1
            elif nx in LINK and j + 2 < n and norm[j + 2] not in stop:
                j += 2
            else:
                break
        part = norm[i:j + 1]
        score = sum(min(len(x), 10) / 5 + 0.4 * min(freq[x], 4) for x in part if x not in stop)
        if any(ch.isdecimal() for x in part for ch in x):
            score += 2
        if len(part) == 1:
            score *= 0.55
        out.append((i, j, score))
        i = j + 1
    return out


def important(texts: list[str], starts: list[float], ends: list[float]) -> set[int]:
    """Indexes of the words to show: about one short phrase every 2.8 seconds, never two within 0.4 s."""
    return {k for i, j in phrases(texts, starts, ends) for k in range(i, j + 1)}


def phrases(texts: list[str], starts: list[float], ends: list[float]) -> list[tuple[int, int]]:
    """The chosen phrases as (first, last) word indexes, in spoken order."""
    if not texts:
        return []
    stop, loose = lists()
    norm = [normalise(t) for t in texts]
    want = (ends[-1] - starts[0]) / 2.8
    got: list[tuple[float, float]] = []
    chosen: list[tuple[int, int]] = []
    ranked = sorted(_phrases(texts, norm, stop), key=lambda p: (-p[2], p[0]))

    def weak(k):
        return norm[k] in loose or norm[k] in stop

    for i, j, score in ranked:
        while j > i and weak(j):
            j -= 1
        while j > i and weak(i):
            i += 1
        if i == j and (norm[i] in loose or len(norm[i]) < 3):
            continue
        if score < (0.7 if len(got) < want else 1.6):
            continue
        a, b = starts[i], ends[j]
        if all(b + 0.4 < g0 or a > g1 + 0.4 for g0, g1 in got):
            got.append((a, b))
            chosen.append((i, j))
    return sorted(chosen)
