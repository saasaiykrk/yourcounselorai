"""Render the EDL: join the kept parts (tiny audio fades at every join, no clicks), frame it for the chosen shape
(layout.py), add subtle punch-ins, burn in captions and graphics, clean and level the voice to −14 LUFS, then a
smaller copy and a cover photo."""
from __future__ import annotations

from pathlib import Path

from .edl import EDL
from .finishing import VOICE_POLISH, logo_overlay
from .layout import Frame, Output, frame_filter
from .media import Media, loudness, run, tool

FPS = 30
FADE = 0.012
FONTS = Path(__file__).resolve().parents[2] / "app" / "growth" / "fonts"
TARGET_LUFS, TARGET_TP, TARGET_LRA = -14.0, -1.5, 11.0


def _escape_filter_path(p: Path) -> str:
    return str(p).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def _cut_graph(keeps: list[tuple[float, float]], video: bool = True, zooms: list[float] | None = None,
               centre: tuple[float, float] = (0.5, 0.4), size: tuple[int, int] | None = None) -> str:
    """Trim and join. `zooms[i]` > 1 punches in on segment i (a jump-cut zoom), centred on the face."""
    parts = []
    cx, cy = centre
    for i, (s, e) in enumerate(keeps):
        d = e - s
        if video:
            z = (zooms or [1.0] * len(keeps))[i]
            zoom = ""
            if z > 1.001:
                zoom = (f",scale=iw*{z:.3f}:ih*{z:.3f},crop=iw/{z:.3f}:ih/{z:.3f}:"
                        f"(iw-ow)*{cx:.3f}:(ih-oh)*{cy:.3f}")
            fit = f"scale={size[0]}:{size[1]}" if size else "scale=trunc(iw/2)*2:trunc(ih/2)*2"
            parts.append(f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=PTS-STARTPTS{zoom},{fit},setsar=1[v{i}]")
        parts.append(f"[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d={FADE},afade=t=out:st={max(0.0, d - FADE):.3f}:d={FADE}[a{i}]")
    if video:
        joins = "".join(f"[v{i}][a{i}]" for i in range(len(keeps)))
        parts.append(f"{joins}concat=n={len(keeps)}:v=1:a=1[vc][ac]")
    else:
        joins = "".join(f"[a{i}]" for i in range(len(keeps)))
        parts.append(f"{joins}concat=n={len(keeps)}:v=0:a=1[ac]")
    return ";".join(parts)


VOICE = ("aresample=48000,highpass=f=80,lowpass=f=12000,afftdn=nf=-25,"
         "acompressor=threshold=0.125:ratio=3:attack=5:release=120:makeup=2,"
         "alimiter=limit=0.5:attack=3:release=60:level=false,"  # gentle compression, peaks capped at -6 dBFS
         + VOICE_POLISH)                                          # presence and de-essing (finishing.py)
NATURAL_VOICE = ("aresample=48000,highpass=f=70,"            # "Studio voice" off: the room as recorded, peaks capped
                 "alimiter=limit=0.5:attack=3:release=60:level=false")


def scene_filter(k: int, last: str, bi: int, ii: int | None, sc: dict, output: Output) -> str:
    """One full-screen scene over [last]: its background, then the icon popping in. Every frame keeps one size:
    FFmpeg 7.1 refuses frames whose size changes ("Frame size or format changed"), so the icon is scaled once and
    the pop is a fade with a springy drop and a gentle bob (position only)."""
    s0, s1 = float(sc["start"]), float(sc["end"])
    on = f"enable='between(t,{s0:.3f},{s1:.3f})'"
    g = (f"[{bi}:v]scale={output.w}:{output.h},setsar=1,format=yuv420p[sb{k}];"
         f"[{last}][sb{k}]overlay=0:0:shortest=1:{on}[sc{k}]")
    if ii is None:
        return g
    size = int(output.w * sc.get("icon_size", 0.40)) // 2 * 2
    cy = sc.get("icon_y", 0.47)
    tau = f"max(t-{s0:.3f},0)"
    # drop in with a springy overshoot, then bob gently while the scene lasts
    bob = (f"H*0.05*pow(max(0,1-{tau}/0.3),2)-H*0.012*sin(min({tau},1.2)*9)*exp(-4*{tau})"
           f"+H*0.004*sin({tau}*2.2)")
    return g + (f";[{ii}:v]format=rgba,scale={size}:{size}:flags=bicubic,fade=t=in:st={s0:.3f}:d=0.15:alpha=1[ic{k}];"
                f"[sc{k}][ic{k}]overlay=x=(W-w)/2:y='H*{cy:.3f}-h/2+{bob}':shortest=1:eval=frame:{on}[si{k}]")


def render(src: str | Path, m: Media, edl: EDL, captions_ass: Path | None, out: Path, output: Output,
           frame: Frame, zooms: list[float] | None = None, hold: float = 0.0, colour: str = "",
           logo: Path | None = None, music: Path | None = None,
           sfx: list[tuple[float, Path]] | None = None, stage_bg: Path | None = None,
           stage_mask: Path | None = None, scenes: list[dict] | None = None, studio_voice: bool = True,
           slow_zooms: list[tuple[float, float]] | None = None) -> dict:
    """`hold`: seconds to hold the last frame (with silence) after the speech, for the end card.
    `colour`: an FFmpeg eq filter (finishing.colour_filter). `logo`: an image shown top-right. `music`: a bed as
    long as the reel, ducked under the voice. `sfx`: (time in the edited reel, sound file) cues.
    `stage_bg`/`stage_mask`: the stage layout's background and the speaker box's rounded mask (frame.mode "stage").
    `scenes`: full-screen icon scenes [{"start", "end", "bg", "icon"}] (scenes.py), drawn under the captions."""
    VOICE = globals()["VOICE"] if studio_voice else NATURAL_VOICE   # noqa: N806
    keeps = edl.keeps()
    if not keeps:
        raise ValueError("Nothing left to render")
    # Zoom centre in source coordinates: the face (crop mode maps it back through the crop).
    if frame.mode in ("crop", "stage"):
        centre = ((frame.crop_x + frame.face_cx * frame.crop_w) / m.width,
                  (frame.crop_y + frame.face_cy * frame.crop_h) / m.height)
    else:
        centre = (frame.face_cx, 0.4)
    graph = _cut_graph(keeps, zooms=zooms, centre=centre, size=(m.width // 2 * 2, m.height // 2 * 2))
    ff = tool("ffmpeg")

    # Pass 1: measure the edited, cleaned voice.
    run([ff, "-v", "error", "-y", "-i", str(src), "-filter_complex",
         _cut_graph(keeps, video=False) + f";[ac]{VOICE}[ao]", "-map", "[ao]", "-f", "wav", str(out.with_suffix(".voice.wav"))])
    meas = loudness(out.with_suffix(".voice.wav"))
    out.with_suffix(".voice.wav").unlink(missing_ok=True)
    # Exact gain to −14 LUFS, then a look-ahead limiter keeps peaks under −3 dBFS (true peak ≤ −1 dBTP after AAC). Very peaky
    # voices lose a little loudness in the limiter, so the limited result is measured again (audio only, fast) and
    # the shortfall added, up to 3 times.
    limiter = "alimiter=limit=0.71:attack=5:release=80:level=false"
    gain = TARGET_LUFS - meas["lufs"]
    for _ in range(3):
        gain = max(-20.0, min(30.0, gain))
        probe_wav = out.with_suffix(".level.wav")
        run([ff, "-v", "error", "-y", "-i", str(src), "-filter_complex",
             _cut_graph(keeps, video=False) + f";[ac]{VOICE},volume={gain:.2f}dB,{limiter}[ao]",
             "-map", "[ao]", "-f", "wav", str(probe_wav)])
        got = loudness(probe_wav)["lufs"]
        probe_wav.unlink(missing_ok=True)
        if abs(got - TARGET_LUFS) <= 0.4:
            break
        gain += TARGET_LUFS - got
    norm = f"volume={gain:.2f}dB,{limiter}"

    extra_inputs: list[str] = []

    def add_input(path: Path, loop: bool = False) -> int:
        extra_inputs.extend((["-loop", "1", "-framerate", str(FPS)] if loop else []) + ["-i", str(path)])
        return 1 + sum(1 for x in extra_inputs if x == "-i") - 1

    bg_label = mask_label = ""
    if frame.mode == "stage":
        bg_label = f"[{add_input(stage_bg, loop=True)}:v]"
        mask_label = f"[{add_input(stage_mask, loop=True)}:v]"
    video = graph + ";" + frame_filter(m, output, frame, FPS, bg=bg_label, mask=mask_label)
    last = "vf"
    if slow_zooms:                                 # an edit list's "slow zoom in": up to 8% over the stretch
        video += f";[{last}]{slow_zoom_filter(slow_zooms, output.w, output.h)}[vz]"
        last = "vz"
    if colour:
        video += f";[{last}]{colour}[vcol]"
        last = "vcol"
    if hold > 0:                                   # hold the last frame for the end card
        video += f";[{last}]tpad=stop_mode=clone:stop_duration={hold:.2f}[vh]"
        last = "vh"
    for k, sc in enumerate(scenes or []):
        bi = add_input(sc["bg"], loop=True)
        ii = add_input(sc["icon"], loop=True) if sc.get("icon") else None
        video += ";" + scene_filter(k, last, bi, ii, sc, output)
        last = f"si{k}" if ii is not None else f"sc{k}"
    if logo is not None:
        li = add_input(logo, loop=True)
        video += f";[{li}:v]" + logo_overlay(output.w, output.h).replace("[LOGOBASE]", f"[{last}]") + ":shortest=1[vl]"
        last = "vl"
    if captions_ass is not None:
        video += (f";[{last}]ass=filename='{_escape_filter_path(captions_ass)}':"
                  f"fontsdir='{_escape_filter_path(FONTS)}'[vo]")
    else:
        video += f";[{last}]null[vo]"
    pad = f",apad=pad_dur={hold:.2f}" if hold > 0 else ""
    if music is None and not sfx:
        video += f";[ac]{VOICE},{norm}{pad}[ao]"
    else:
        video += f";[ac]{VOICE},{norm}{pad}[voice]"
        mix = ["[vmain]"]
        if music is not None:
            mi = add_input(music)
            video += (f";[voice]asplit=2[vmain][vsc];[{mi}:a]aresample=48000[mus];"
                      f"[mus][vsc]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=350[mduck]")
            mix.append("[mduck]")
        else:
            video += ";[voice]anull[vmain]"
        for k, (t, path) in enumerate(sfx or []):
            si = add_input(path)
            ms = int(t * 1000)
            video += f";[{si}:a]aresample=48000,adelay={ms}|{ms},volume=0.4[s{k}]"
            mix.append(f"[s{k}]")
        video += (f";{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=first,"
                  f"alimiter=limit=0.71:level=false[ao]")
    run([ff, "-v", "error", "-y", "-i", str(src), *extra_inputs, "-filter_complex", video, "-map", "[vo]", "-map", "[ao]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-profile:v", "high",
         "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
         str(out)])
    # Final guarantee: measure the finished file; if it is off target, correct the audio only (video copied).
    # Each try starts again from the first render with the total correction so far: the limiter can hold a raise
    # back (peaky music such as bells), so one or two steps were sometimes not enough (−15.2 LUFS seen in CI).
    first = out.with_suffix(".first.mp4")
    total = 0.0
    try:
        for _ in range(4):
            delta = TARGET_LUFS - loudness(out)["lufs"]
            if abs(delta) <= 0.4:
                break
            if not first.exists():
                out.replace(first)
            total = max(-20.0, min(20.0, total + delta))
            fixed = out.with_suffix(".fix.mp4")
            run([ff, "-v", "error", "-y", "-i", str(first), "-map", "0:v", "-map", "0:a", "-c:v", "copy",
                 "-af", f"volume={total:.2f}dB,{limiter}", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                 "-movflags", "+faststart", str(fixed)])
            fixed.replace(out)
        else:
            # Still short after 4 tries: the −3 dBFS limiter caps the raise on very peaky audio (−15.0 LUFS seen in
            # CI). FFmpeg's loudness normaliser reaches −14 by gently compressing, with the true peak held at −1.5.
            if abs(TARGET_LUFS - loudness(out)["lufs"]) > 0.4:
                fixed = out.with_suffix(".fix.mp4")
                run([ff, "-v", "error", "-y", "-i", str(out), "-map", "0:v", "-map", "0:a", "-c:v", "copy",
                     "-af", f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TP}:LRA={TARGET_LRA},aresample=48000",
                     "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(fixed)])
                fixed.replace(out)
    finally:
        first.unlink(missing_ok=True)
    return {"voice_before": meas, "gain_db": round(gain, 2)}


def slow_zoom_filter(spans: list[tuple[float, float]], w: int, h: int, amount: float = 0.08) -> str:
    """A slow push-in during each (start, end) stretch of the edited video, back to normal after it; centred a
    little above the middle, where the face usually is."""
    terms = "+".join(f"between(it,{a:.2f},{b:.2f})*{amount}*(it-{a:.2f})/{max(0.5, b - a):.2f}"
                     for a, b in spans[:60])
    return (f"zoompan=z='1+{terms}':d=1:x='iw/2-iw/zoom/2':y='(ih-ih/zoom)*0.4':s={w}x{h}:fps={FPS}")


def small_copy(src: Path, out: Path) -> Path:
    """Short side 720 px, same shape."""
    run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(src), "-vf",
         "scale='if(gt(iw,ih),-2,720)':'if(gt(iw,ih),720,-2)'", "-c:v", "libx264",
         "-preset", "veryfast", "-crf", "23", "-c:a", "copy", "-movflags", "+faststart", str(out)])
    return out


def cover(src: Path, at: float, out: Path) -> Path:
    run([tool("ffmpeg"), "-v", "error", "-y", "-ss", f"{max(0.0, at):.2f}", "-i", str(src), "-frames:v", "1",
         "-q:v", "3", str(out)])
    return out
