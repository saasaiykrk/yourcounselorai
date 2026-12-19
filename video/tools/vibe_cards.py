"""Draw the app's vibe picture cards with the real engine (backgrounds, speaker box, icon scene look, title and
caption styles), so each card shows what that vibe's edit looks like. Run from the repo root:
    python -m video.tools.vibe_cards mobile/assets/reel_vibes
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from video.reel import captions, icons, scenes, vibes
from video.reel.captions import _bgr, _ts, escape, header, style_line
from video.reel.pipeline import caption_look
from video.reel.render import FONTS, _escape_filter_path

W, H = 1080, 1920
SPEAKER = "1f9d1"          # a person icon stands in for the speaker
SCENE_ICON = {"clean_explainer": "1f4a1", "hype_punch": "1f525", "calm_story": "1f33f", "noor": "2728",
              "news_desk": "1f4e3", "desi_masti": "1f389", "midnight_premium": "1f319", "explainer_doc": "1f4cb",
              "dark_cinematic": "1f3ac", "sketch_flow": "270f", "layer_cut": "1f9e9"}


def card(v: vibes.Vibe, dest: Path, tmp: Path) -> None:
    st = vibes.stage_geometry(W, H)
    stage = v.layout == "stage"
    box = (st.box_x, st.box_y, st.box_w, st.box_h, st.radius)
    bg = vibes.background(v, W, H, tmp / "bg.png", box=box if stage else None,
                          glow=None if stage else (0.5, 0.42, 0.3))
    cap = caption_look(v.caption, v, on_stage=stage)
    events = []
    if stage:
        events += scenes.title_events("Calm your busy mind", 1.0, [], st, W, v)
    else:
        events += scenes.scene_events([{"start": 0, "end": 1, "headline": "Focus on one thing", "icon": ""}], W, H, v)
    margin = st.caption_margin if stage else int(H * 0.29)
    words = ["ONE", "SMALL", "STEP"] if cap.upper else ["One", "small", "step"]
    hi = _bgr(cap.highlight)
    if cap.animation == "boxword":
        text = (f"{escape(words[0])} {{\\3c{hi}\\c{_bgr(cap.box_colour)}}}\\h{escape(words[1])}\\h{{\\r}} "
                f"{escape(words[2])}")
    elif cap.max_words == 1:
        text = f"{{\\c{hi}}}{escape(words[1])}"
    else:
        text = f"{escape(words[0])} {{\\c{hi}}}{escape(words[1])}{{\\r}} {escape(words[2])}"
    events.append(f"Dialogue: 0,{_ts(0)},{_ts(1)},Cap,,0,0,0,,{text}")
    ass = header(W, H, [style_line("Cap", cap, 1.0, 2, margin)] + scenes.scene_styles(v, 1.0)) + "\n".join(events)
    (tmp / "c.ass").write_text(ass + "\n", encoding="utf-8")
    person = icons.path(SPEAKER)
    icon = icons.path(SCENE_ICON[v.key])
    if stage:
        # the speaker box: a soft panel with a person, then a small scene icon peeking in the corner
        graph = (f"[1:v]scale={int(st.box_w * 0.62)}:-1[p];[0:v][p]overlay={st.box_x + int(st.box_w * 0.19)}:"
                 f"{st.box_y + int(st.box_h * 0.3)}[a];[2:v]scale=230:-1[i];[a][i]overlay={st.box_x + st.box_w - 260}:"
                 f"{st.box_y + 30}[b]")
    else:
        graph = (f"[2:v]scale=440:-1[i];[0:v][i]overlay=(W-w)/2:{int(H * 0.42) - 220}[b]")
    graph += f";[b]ass=filename='{_escape_filter_path(tmp / 'c.ass')}':fontsdir='{_escape_filter_path(FONTS)}'," \
             f"scale=360:640:flags=lanczos[o]"
    loop = ["-loop", "1", "-framerate", "10", "-t", "1"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", *loop, "-i", str(bg), *loop, "-i", str(person), *loop, "-i",
                    str(icon), "-filter_complex", graph, "-map", "[o]", "-ss", "0.6", "-frames:v", "1", "-q:v", "4",
                    str(dest)], check=True)


def main(out: str) -> None:
    d = Path(out)
    d.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        for v in vibes.VIBES.values():
            card(v, d / f"{v.key}.jpg", Path(t))
    print(f"{len(vibes.VIBES)} cards in {d}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "mobile/assets/reel_vibes")
