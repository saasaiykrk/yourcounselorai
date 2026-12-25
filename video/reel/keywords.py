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


# Common words that are never "the keyword" on their own, even when long.
GENERIC = {"important", "really", "happened", "happen", "happens", "thing", "things", "something", "someone",
           "somebody", "people", "today", "everything", "anything", "nothing", "little", "maybe", "always",
           "sometimes", "first", "second", "third", "fourth", "fifth", "number", "point", "points", "minute",
           "minutes", "second", "seconds", "means", "mean", "means", "write", "start", "stop", "think", "feel",
           "felt", "tell", "talk", "make", "makes", "give", "take", "keep", "need", "want", "know", "said", "says",
           "everyone", "anyone", "together", "another", "other", "others", "every", "simple", "easy", "great",
           "ever", "never", "very", "much", "zaroori", "sabse", "pehla", "doosra", "teesra", "chautha", "ज़रूरी", "सबसे", "पहला", "दूसरा"}
TOPIC_GAP, KEY_GAP = 2.0, 1.5        # seconds: the same topic word again; any two keywords


def keywords(texts: list[str], starts: list[float], ends: list[float], topic: str = "") -> list[tuple[int, int]]:
    """Owner, 25 Dec 2026: "only the keyword", e.g. just "gaslighting", not a phrase. The topic word every time it
    is said, plus the strongest word of each important phrase when it is a real keyword (long or repeated, not a
    common word). Two words only when both belong to the topic ("self awareness"). Returns (first, last) word
    indexes in spoken order."""
    if not texts:
        return []
    stop, loose = lists()
    norm = [normalise(t) for t in texts]
    freq: dict[str, int] = {}
    for t in norm:
        freq[t] = freq.get(t, 0) + 1

    def usable(t: str) -> bool:
        return len(t) >= 4 and t not in stop and t not in loose and t not in GENERIC

    # From a title, only real keywords: its longest word, and its words that are said more than once.
    cand = [w for w in (normalise(x) for x in topic.split()) if usable(w)]
    longest = max((w for w in cand if len(w) >= 5), key=len, default=None)
    topic_words = {w for w in cand if freq.get(w, 0) >= 2} | ({longest} if longest else set())
    if not topic_words:                                  # no topic given: the most repeated real word, if any
        rep = sorted((t for t in freq if usable(t) and len(t) >= 5 and freq[t] >= 2), key=lambda t: (-freq[t], -len(t)))
        topic_words = set(rep[:1])

    def strength(k: int) -> float:
        t = norm[k]
        if not usable(t):
            return -1.0
        return (5 if t in topic_words else 0) + min(len(t), 12) / 4 + 0.8 * min(freq[t] - 1, 3) + (2 if t.isdecimal() else 0)

    picked: list[tuple[int, int]] = []

    def free(a: int, b: int, gap: float) -> bool:
        return all(starts[a] > ends[y] + gap or ends[b] + gap < starts[x] for x, y in picked)

    for k, t in enumerate(norm):                         # 1. the topic word, every time (not twice within 2 s)
        if t in topic_words and free(k, k, TOPIC_GAP):
            b = k + 1 if k + 1 < len(norm) and norm[k + 1] in topic_words and norm[k + 1] != t else k
            picked.append((k, b))
    for i, j in phrases(texts, starts, ends):            # 2. one strong keyword from each key phrase
        best = max(range(i, j + 1), key=lambda k: (strength(k), -k))
        t = norm[best]
        strong = strength(best) > 0 and (len(t) >= 6 or freq[t] >= 2 or t.isdecimal())
        if strong and t not in topic_words and free(best, best, KEY_GAP):
            picked.append((best, best))
    return sorted(picked)
