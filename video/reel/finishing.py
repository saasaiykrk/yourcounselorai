"""Professional finishing (handover §17–19): voice polish, background music with ducking, sound effects, gentle
colour correction, logo. Music and sound effects are SYNTHESISED here with FFmpeg (no third-party recordings), so
there is no copyright or licence question; a counsellor's own licensed track can be passed instead.

Defaults are restrained: natural intensity and calm presets get no sound effects; music sits about 20 dB under the
voice and dips further while someone speaks; colour is corrected only when the picture is clearly too dark or bright."""
from __future__ import annotations

import hashlib
import json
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


TRACKS = Path(__file__).resolve().parent.parent / "assets" / "music"   # our own library (tools/compose_tracks.py)
BED_LUFS = -22                    # music about 8 dB under the voice (-14): clearly heard, never over the words
                                  # (was -28 with hard ducking: almost silent on phone speakers)
MUSIC_LEVELS = {"low": -26, "medium": BED_LUFS, "high": -19}   # the counsellor's choice; high stays under the voice


# The editor chooses the music from what is said (plain code, no AI): heavy topics never get upbeat music.
MOOD_WORDS = {
    "heavy": "grief loss lost died death suicide alone lonely depression depressed trauma abuse cry crying hurt pain "
             "sad breakup heartbreak dukh akela akelapan rona dard udaas maut tanha dukhi",
    "calming": "anxiety anxious panic stress stressed sleep breathe breath breathing relax calm overthinking worry "
               "worried fear chinta ghabrahat neend saans shaant tension darr",
    "energy": "confidence confident motivation motivated goal goals success start achieve growth habit habits "
              "discipline win winning jeet himmat kamyab shuruaat energy strong",
    "focus": "study exam exams focus productivity tips steps plan routine padhai dhyan concentration work",
    "hope": "hope better heal healing recover change grow umeed behtar thik",
}
_MOOD_SETS = {k: set(v.split()) for k, v in MOOD_WORDS.items()}


def choose_mood(words: list[str], seconds: float, fallback: str | None) -> tuple[str, str]:
    """(mood, why) from the spoken words and the pace."""
    toks = [w.lower().strip(".,!?;:\"'()।") for w in words]
    score = {k: sum(t in v for t in toks) for k, v in _MOOD_SETS.items()}
    pace = len(toks) / seconds if seconds > 0 else 0
    if score["heavy"] >= 2:
        return ("emotional" if score["heavy"] >= score["calming"] else "soothing"), "a heavy topic: gentle music"
    if score["calming"] >= 2 and score["calming"] >= score["energy"]:
        return "soothing", "calming words: soothing music"
    if score["energy"] >= 2 and score["heavy"] == 0:
        return ("uplifting" if pace >= 2.4 else "hopeful"), "a motivating topic"
    if score["focus"] >= 2:
        return ("lofi" if pace < 2.6 else "focus"), "tips and steps: a steady beat"
    if score["hope"] >= 2:
        return "hopeful", "a hopeful message"
    if pace >= 2.9:
        return "uplifting", "fast, lively speech"
    return (fallback or "calm"), "the style of the reel"


def library() -> list[dict]:
    """The music library: [{"id", "name", "mood", "file", "licence", ...}]."""
    try:
        return json.loads((TRACKS / "tracks.json").read_text())["tracks"]
    except (OSError, ValueError, KeyError):
        return []


def pick(choice: str | None, mood: str | None, seed: str = "") -> dict | None:
    """A track: the one the counsellor chose, or one of the mood's tracks (the same job always gets the same)."""
    tracks = [t for t in library() if (TRACKS / t["file"]).exists()]
    chosen = next((t for t in tracks if t["id"] == choice), None)
    if chosen:
        return chosen
    pool = [t for t in tracks if t["mood"] == mood]
    return pool[int(hashlib.sha256(seed.encode()).hexdigest(), 16) % len(pool)] if pool else None


def music(mood: str, seconds: float, dest: Path, track: str | None = None, seed: str = "",
          level: str = "medium") -> Path:
    """The music bed, `seconds` long: a track from our library (chosen, or picked for the mood) looped smoothly;
    without the library, a soft synthesised bed."""
    t = pick(track, mood, seed)
    lufs = MUSIC_LEVELS.get(level, BED_LUFS)
    if t and t["mood"] == "intro":                 # an opener plays once at the start, then the voice carries on
        run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(TRACKS / t["file"]), "-af",
             f"afade=t=out:st={max(0.5, t['seconds'] - 1.5):.2f}:d=1.5,apad,atrim=0:{seconds:.2f},"
             f"loudnorm=I={lufs}:TP=-6,aformat=channel_layouts=stereo", "-ar", "48000", str(dest)])
        return dest
    if t:
        return loop_bed(TRACKS / t["file"], seconds, dest, lufs=lufs)
    tones, pulse = MUSIC_MOODS.get(mood, MUSIC_MOODS["calm"])
    inputs, mix = [], []
    for i, f in enumerate(tones):
        inputs += ["-f", "lavfi", "-i", f"sine=frequency={f}:sample_rate=48000:duration={seconds + 1:.2f}"]
        mix.append(f"[{i}:a]volume={0.5 if i == 0 else 0.22},tremolo=f={pulse * (1 + i * 0.17):.3f}:d=0.35[t{i}]")
    graph = ";".join(mix) + ";" + "".join(f"[t{i}]" for i in range(len(tones))) + \
        f"amix=inputs={len(tones)}:normalize=0,lowpass=f=1800,aecho=0.8:0.7:120|240:0.25|0.15," \
        f"afade=t=in:d=2,afade=t=out:st={max(0.0, seconds - 2.5):.2f}:d=2.5,atrim=0:{seconds:.2f}," \
        f"loudnorm=I={lufs}:TP=-6,aformat=channel_layouts=stereo[m]"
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


FADE = 0.6                        # music fades out and back in over this, around a quiet stretch


def quiet_filter(quiet: list[tuple[float, float]] | None) -> str:
    """No music in each stretch, with a short fade on both sides instead of a hard cut."""
    return "".join(f",volume='clip(max(({a:.2f}-t)/{FADE},(t-{b:.2f})/{FADE}),0,1)':eval=frame"
                   for a, b in (quiet or [])[:40])


def loop_bed(track: Path, seconds: float, dest: Path, xfade: float = 6.0, lufs: float = BED_LUFS) -> Path:
    """A music bed of any length from one licensed track: it loops with long equal-power crossfades, so the join
    isn't heard, and fades out at the end (idea from an MIT-licensed editor the owner shared)."""
    length = float(run([tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                        str(track)], timeout=60).stdout.strip() or 0)
    xfade = max(0.5, min(xfade, length / 3))
    n = 1 if length >= seconds else 1 + int((seconds - length) // (length - xfade)) + 1
    inputs = [x for _ in range(n) for x in ("-i", str(track))]
    chain, last = [], "[0:a]"
    for i in range(1, n):
        chain.append(f"{last}[{i}:a]acrossfade=d={xfade:.2f}:c1=qsin:c2=qsin[x{i}]")
        last = f"[x{i}]"
    graph = ";".join(chain + [f"{last}atrim=0:{seconds:.2f},afade=t=in:d=1.5,"
                              f"afade=t=out:st={max(0.0, seconds - 3):.2f}:d=3,loudnorm=I={lufs}:TP=-6,"
                              "aformat=channel_layouts=stereo[m]"])
    run([tool("ffmpeg"), "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[m]", "-ar", "48000",
         str(dest)])
    return dest


def add_music(video: Path, bed: Path, dest: Path, quiet: list[tuple[float, float]] | None = None) -> Path:
    """The same reel with the music bed ducked under the voice: audio re-mixed, video copied (seconds, not a
    re-render). The music-free file stays as it is, for counsellors who pick a track inside Instagram. `quiet`:
    stretches with no music at all (an edit list's "No music")."""
    mute = quiet_filter(quiet)
    mixed = dest.with_name(dest.stem + "_mix.mov")              # uncompressed sound until it is mastered
    run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(video), "-i", str(bed), "-filter_complex",
         f"[0:a]asplit=2[v][sc];[1:a]aresample=48000{mute}[m];"
         "[m][sc]sidechaincompress=threshold=0.05:ratio=2.5:attack=30:release=500[duck];"
         "[v][duck]amix=inputs=2:normalize=0:duration=first[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "pcm_s16le", "-ar", "48000", str(mixed)])
    master(mixed, dest)
    mixed.unlink(missing_ok=True)
    return dest


def master(src: Path, dest: Path, lufs: float = -14.0) -> Path:
    """Loudness mastering of the finished mix (voice + music) to -14 LUFS, true peak under -1.5 dBTP: measure, apply
    exactly that correction (idea from an MIT-licensed editor the owner shared), measure the result again and add
    what the limiter held back. Video copied. The limiter sits at -2.5 dBFS: peaks between samples after AAC encoding
    can rise up to about 1.5 dB above it. Review, 25 Dec 2026: one pass left peaky mixes (bells) at -15 to -18 LUFS,
    so up to 4 passes, then (only if still short) a gentle compressor before the limiter."""
    from .media import loudness

    def encode(gain: float, out: Path, squeeze: bool = False) -> None:
        # squeeze: a gentle compressor first (only when the limiter alone can't reach the target), so the peaks
        # come down and the level can come up; reels that already reach it are never compressed.
        comp = "acompressor=threshold=0.1:ratio=3:attack=5:release=120:knee=4," if squeeze else ""
        run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(src), "-af",
             f"volume={gain:.2f}dB,{comp}alimiter=limit={10 ** (-2.5 / 20):.3f}:level=false:attack=5:release=50,"
             "aresample=48000",
             "-map", "0:v", "-map", "0:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
             "-movflags", "+faststart", str(out)])

    # A peaky mix can get quieter when raised (the limiter clamps harder), so every try is measured and the closest
    # one is kept, never simply the last.
    best = (99.0, 0.0, False)
    for squeeze in (False, True):
        gain = max(-20.0, min(20.0, lufs - loudness(src)["lufs"]))   # exactly what is missing, the same on any FFmpeg
        for _ in range(4):
            encode(gain, dest, squeeze)
            delta = lufs - loudness(dest)["lufs"]
            if abs(delta) < best[0]:
                best = (abs(delta), gain, squeeze)
            if abs(delta) <= 0.4:
                return dest
            gain = max(-20.0, min(30.0, gain + delta))
    encode(best[1], dest, best[2])                # the closest of all the tries
    return dest
