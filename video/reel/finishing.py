"""Professional finishing (handover §17–19): voice polish, background music with ducking, sound effects, gentle
colour correction, logo. Music and sound effects are SYNTHESISED here with FFmpeg (no third-party recordings), so
there is no copyright or licence question; a counsellor's own licensed track can be passed instead.

Defaults are restrained: natural intensity and calm presets get no sound effects; music sits about 20 dB under the
voice and dips further while someone speaks; colour is corrected only when the picture is clearly too dark or bright."""
from __future__ import annotations

from pathlib import Path

from .media import run, tool

# Voice polish on top of render.VOICE: presence lift for clarity, then a de-esser for harsh "s" sounds.
VOICE_POLISH = "equalizer=f=3200:t=q:w=1.2:g=2.5,equalizer=f=200:t=q:w=1:g=-1.5,deesser=i=0.3"

MUSIC_MOODS = {
    # chord tones (Hz) and pulse speed; soft sine pads with slow movement and a little space
    "calm": ([110.0, 220.0, 261.63, 329.63, 392.0], 0.12),
    "uplifting": ([130.81, 261.63, 329.63, 392.0, 493.88], 0.25),
    "focus": ([98.0, 196.0, 293.66, 349.23, 440.0], 0.18),
}
PRESET_MUSIC = {"calm_counsellor": "calm", "minimal_luxury": "calm", "dynamic_viral": "uplifting",
                "motion_graphics": "focus", "documentary": "focus", "clean_expert": None}
SFX_FOR = {"title": "whoosh", "quote": "whoosh", "end_card": "whoosh", "keyword": "pop", "counter": "pop",
           "callout": "pop", "question": "pop", "steps": "tick", "comparison": "whoosh", "definition": "tick",
           "progress": "tick"}


def music(mood: str, seconds: float, dest: Path) -> Path:
    """A soft, original ambient bed of `seconds` length (fades in and out)."""
    tones, pulse = MUSIC_MOODS.get(mood, MUSIC_MOODS["calm"])
    inputs, mix = [], []
    for i, f in enumerate(tones):
        inputs += ["-f", "lavfi", "-i", f"sine=frequency={f}:sample_rate=48000:duration={seconds + 1:.2f}"]
        mix.append(f"[{i}:a]volume={0.5 if i == 0 else 0.22},tremolo=f={pulse * (1 + i * 0.17):.3f}:d=0.35[t{i}]")
    graph = ";".join(mix) + ";" + "".join(f"[t{i}]" for i in range(len(tones))) + \
        f"amix=inputs={len(tones)}:normalize=0,lowpass=f=1800,aecho=0.8:0.7:120|240:0.25|0.15," \
        f"afade=t=in:d=2,afade=t=out:st={max(0.0, seconds - 2.5):.2f}:d=2.5,atrim=0:{seconds:.2f}," \
        f"loudnorm=I=-28:TP=-8,aformat=channel_layouts=stereo[m]"      # ~14 dB under the voice (-34 was too faint)
    run([tool("ffmpeg"), "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[m]", "-ar", "48000",
         str(dest)])
    return dest


SFX_SOURCES = {
    "whoosh": ("anoisesrc=color=pink:sample_rate=48000:duration=0.5:amplitude=0.6",
               "highpass=f=500,lowpass=f=4000,afade=t=in:d=0.28:curve=exp,afade=t=out:st=0.28:d=0.22"),
    "pop": ("sine=frequency=660:sample_rate=48000:duration=0.09",
            "afade=t=in:d=0.005,afade=t=out:st=0.02:d=0.07,volume=0.8"),
    "tick": ("sine=frequency=1800:sample_rate=48000:duration=0.03", "afade=t=out:st=0.005:d=0.025,volume=0.5"),
}


def sfx(kind: str, dest: Path) -> Path:
    src, fx = SFX_SOURCES[kind]
    run([tool("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", src, "-af", fx + ",aformat=channel_layouts=stereo",
         "-ar", "48000", str(dest)])
    return dest


def sfx_cues(items: list[dict], intensity: str, preset: str, scenes: list[dict] | None = None,
             quiet: bool = False) -> list[tuple[float, str]]:
    """Sound effects at graphic and scene entrances: none for natural or calm styles (`quiet`: the vibe has no
    sound effects); at most one every 2.5 s. A scene cut gets a whoosh."""
    if quiet or intensity == "natural" or preset in ("calm_counsellor", "minimal_luxury"):
        return []
    cues, last = [], -9.0
    items = list(items) + [{"component": "quote", "start": sc["start"]} for sc in scenes or []]
    for it in sorted(items, key=lambda x: x["start"]):
        kind = SFX_FOR.get(it["component"])
        if kind and it["start"] - last >= 2.5:
            cues.append((round(float(it["start"]), 2), kind))
            last = it["start"]
    return cues


def colour_filter(brightness: float | None, keep_original: bool = False) -> str:
    """Gentle correction from the measured brightness (analyze.py); never a heavy 'look'."""
    if keep_original or brightness is None:
        return ""
    if brightness < 70:
        return "eq=gamma=1.18:brightness=0.03:saturation=1.04"
    if brightness < 95:
        return "eq=gamma=1.08:saturation=1.03"
    if brightness > 200:
        return "eq=gamma=0.9:contrast=1.03"
    return "eq=contrast=1.02:saturation=1.03"


def logo_overlay(out_w: int, out_h: int) -> str:
    """Logo filter fragment: [base][logo] → top-right, about 11% of the short side, 85% opaque."""
    size = int(min(out_w, out_h) * 0.11)
    margin = int(min(out_w, out_h) * 0.04)
    return (f"scale={size}:-1,format=rgba,colorchannelmixer=aa=0.85[lg];"
            f"[LOGOBASE][lg]overlay=W-w-{margin}:{margin + int(out_h * (0.05 if out_h > out_w else 0))}")


def add_music(video: Path, bed: Path, dest: Path, quiet: list[tuple[float, float]] | None = None) -> Path:
    """The same reel with the music bed ducked under the voice: audio re-mixed, video copied (seconds, not a
    re-render). The music-free file stays as it is, for counsellors who pick a track inside Instagram. `quiet`:
    stretches with no music at all (an edit list's "No music")."""
    mute = "".join(f",volume=0:enable='between(t,{a:.2f},{b:.2f})'" for a, b in (quiet or [])[:40])
    run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(video), "-i", str(bed), "-filter_complex",
         f"[0:a]asplit=2[v][sc];[1:a]aresample=48000{mute}[m];"
         "[m][sc]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=350[duck];"
         "[v][duck]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.71:level=false[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-movflags", "+faststart", str(dest)])
    return dest
