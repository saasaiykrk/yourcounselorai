"""Burned-in captions as an ASS subtitle file (rendered by FFmpeg's libass): short lines, current word highlighted,
kept inside Instagram's safe area (clear of the top bar and the bottom caption/buttons area)."""
from __future__ import annotations

from dataclasses import dataclass

from .edl import EDL

W, H = 1080, 1920


@dataclass(frozen=True)
class CaptionStyle:
    name: str = "highlight"
    font: str = "Poppins"
    size: int = 84
    colour: str = "FFFFFF"        # RRGGBB
    highlight: str = "FFD84D"
    outline: int = 6
    max_words: int = 4
    max_chars: int = 24
    bottom_margin: int = 560      # px from the bottom: above Instagram's caption and buttons


def _bgr(rgb: str) -> str:
    rgb = rgb.lstrip("#")
    return f"&H00{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}".upper()


def _ts(t: float) -> str:
    cs = max(0, int(round(t * 100)))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", " ")


def lines(edl: EDL, style: CaptionStyle) -> list[list[tuple[str, float, float]]]:
    """Group kept words into short caption lines. A line breaks after punctuation, a pause, or when full."""
    out: list[list[tuple[str, float, float]]] = []
    cur: list[tuple[str, float, float]] = []
    for w, s, e in edl.kept_words():
        if cur and (len(cur) >= style.max_words
                    or len(" ".join(x[0] for x in cur)) + 1 + len(w.text) > style.max_chars
                    or s - cur[-1][2] > 0.35):
            out.append(cur)
            cur = []
        cur.append((w.text, s, e))
        if w.text[-1:] in ".?!,;:":
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def ass(edl: EDL, style: CaptionStyle | None = None) -> str:
    st = style or CaptionStyle()
    head = (
        "[Script Info]\nScriptType: v4.00+\nWrapStyle: 2\nScaledBorderAndShadow: yes\n"
        f"PlayResX: {W}\nPlayResY: {H}\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding\n"
        f"Style: Cap,{st.font},{st.size},{_bgr(st.colour)},{_bgr(st.highlight)},&H00000000,&H64000000,-1,0,0,0,"
        f"100,100,0,0,1,{st.outline},2,2,80,80,{st.bottom_margin},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    events = []
    hi = _bgr(st.highlight)
    for line in lines(edl, st):
        end_of_line = line[-1][2] + 0.15
        for i, (_, s, _e) in enumerate(line):
            nxt = line[i + 1][1] if i + 1 < len(line) else end_of_line
            parts = []
            for j, (t, _, _) in enumerate(line):
                text = _escape(t)
                parts.append(f"{{\\c{hi}}}{text}{{\\r}}" if (j == i and st.name == "highlight") else text)
            events.append(f"Dialogue: 0,{_ts(s)},{_ts(max(nxt, s + 0.05))},Cap,,0,0,0,,{' '.join(parts)}")
    return head + "\n".join(events) + "\n"
