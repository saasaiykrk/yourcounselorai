"""Render the EDL: join the kept parts (tiny audio fades at every join, no clicks), make it 1080×1920,
burn in captions, clean and level the voice to −14 LUFS (two passes), then 720p and a cover photo."""
from __future__ import annotations

from pathlib import Path

from .edl import EDL
from .media import Media, loudness, run, tool

W, H, FPS = 1080, 1920, 30
FADE = 0.012
FONTS = Path(__file__).resolve().parents[2] / "app" / "growth" / "fonts"
TARGET_LUFS, TARGET_TP, TARGET_LRA = -14.0, -1.5, 11.0


def _escape_filter_path(p: Path) -> str:
    return str(p).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def _cut_graph(keeps: list[tuple[float, float]], video: bool = True) -> str:
    parts = []
    for i, (s, e) in enumerate(keeps):
        d = e - s
        if video:
            parts.append(f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=PTS-STARTPTS[v{i}]")
        parts.append(f"[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d={FADE},afade=t=out:st={max(0.0, d - FADE):.3f}:d={FADE}[a{i}]")
    if video:
        joins = "".join(f"[v{i}][a{i}]" for i in range(len(keeps)))
        parts.append(f"{joins}concat=n={len(keeps)}:v=1:a=1[vc][ac]")
    else:
        joins = "".join(f"[a{i}]" for i in range(len(keeps)))
        parts.append(f"{joins}concat=n={len(keeps)}:v=0:a=1[ac]")
    return ";".join(parts)


def _frame(m: Media) -> str:
    """Vertical sources fill the frame; landscape ones sit over a soft, blurred copy of themselves."""
    if m.vertical:
        return (f"[vc]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,"
                f"fps={FPS}[vf]")
    return (f"[vc]split[bg][fg];[bg]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
            f"gblur=sigma=40,eq=brightness=-0.12[bgb];[fg]scale={W}:-2[fgs];"
            f"[bgb][fgs]overlay=0:(H-h)/2-{H // 10},setsar=1,fps={FPS}[vf]")


VOICE = ("aresample=48000,highpass=f=80,lowpass=f=12000,afftdn=nf=-25,"
         "acompressor=threshold=0.125:ratio=3:attack=5:release=120:makeup=2,"
         "alimiter=limit=0.5:attack=3:release=60:level=false")  # gentle compression, peaks capped at -6 dBFS


def render(src: str | Path, m: Media, edl: EDL, captions_ass: Path | None, out: Path) -> dict:
    keeps = edl.keeps()
    if not keeps:
        raise ValueError("Nothing left to render")
    graph = _cut_graph(keeps)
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

    video = graph + ";" + _frame(m)
    if captions_ass is not None:
        video += (f";[vf]ass=filename='{_escape_filter_path(captions_ass)}':"
                  f"fontsdir='{_escape_filter_path(FONTS)}'[vo]")
    else:
        video += ";[vf]null[vo]"
    video += f";[ac]{VOICE},{norm}[ao]"
    run([ff, "-v", "error", "-y", "-i", str(src), "-filter_complex", video, "-map", "[vo]", "-map", "[ao]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-profile:v", "high",
         "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
         str(out)])
    # Final guarantee: measure the finished file; if it is off target, correct the audio only (video copied).
    for _ in range(2):
        got = loudness(out)
        delta = TARGET_LUFS - got["lufs"]
        if abs(delta) <= 0.4:
            break
        fixed = out.with_suffix(".fix.mp4")
        run([ff, "-v", "error", "-y", "-i", str(out), "-map", "0:v", "-map", "0:a", "-c:v", "copy",
             "-af", f"volume={delta:.2f}dB,{limiter}", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
             "-movflags", "+faststart", str(fixed)])
        fixed.replace(out)
    return {"voice_before": meas, "gain_db": round(gain, 2)}


def small_copy(src: Path, out: Path) -> Path:
    run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(src), "-vf", "scale=720:1280", "-c:v", "libx264",
         "-preset", "veryfast", "-crf", "23", "-c:a", "copy", "-movflags", "+faststart", str(out)])
    return out


def cover(src: Path, at: float, out: Path) -> Path:
    run([tool("ffmpeg"), "-v", "error", "-y", "-ss", f"{max(0.0, at):.2f}", "-i", str(src), "-frames:v", "1",
         "-q:v", "3", str(out)])
    return out
