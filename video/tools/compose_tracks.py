"""Composes the reel music library: original tracks made by this code (no samples, no third-party recordings), so
YourCounselor owns them and they are free to use in any counsellor's video. Run once to (re)build
video/assets/music/*.m4a and tracks.json:

    python video/tools/compose_tracks.py

Each track is a seamless loop (the editor crossfades it to any length, finishing.loop_bed). Mid-range parts (piano,
pluck, pad around 200-2000 Hz) so it is heard on phone speakers, not only on headphones.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

SR = 44100
OUT = Path(__file__).resolve().parents[1] / "assets" / "music"
NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}


def hz(name: str) -> float:
    n, octave = name[:-1], int(name[-1])
    return 440.0 * 2 ** ((NOTE[n] + 12 * (octave + 1) - 69) / 12)


def chord(root: str, kind: str = "maj", octave: int = 3) -> list[float]:
    base = NOTE[root] + 12 * (octave + 1)
    steps = {"maj": (0, 4, 7, 12), "min": (0, 3, 7, 12), "maj7": (0, 4, 7, 11), "min7": (0, 3, 7, 10),
             "sus2": (0, 2, 7, 12)}[kind]
    return [440.0 * 2 ** ((base + s - 69) / 12) for s in steps]


def env(n: int, attack: float, decay: float) -> np.ndarray:
    t = np.arange(n) / SR
    a = np.minimum(1.0, t / max(attack, 1e-3))
    return a * np.exp(-t / decay)


def tone(f: float, secs: float, kind: str) -> np.ndarray:
    n = int(secs * SR)
    t = np.arange(n) / SR
    if kind == "piano":           # bright attack, harmonics that fade faster than the fundamental
        x = sum((0.6 / k) * np.sin(2 * np.pi * f * k * t) * np.exp(-t * (1.2 + k * 0.9)) for k in range(1, 7))
        return x * env(n, 0.004, 1.6)
    if kind == "pluck":
        x = sum((0.5 / k) * np.sin(2 * np.pi * f * k * t) * np.exp(-t * (2.5 + k * 2.0)) for k in range(1, 8))
        return x * env(n, 0.002, 0.7)
    if kind == "pad":             # slow, warm, a little chorus
        x = sum(np.sin(2 * np.pi * f * d * t) for d in (0.997, 1.0, 1.003)) / 3
        x += 0.25 * np.sin(2 * np.pi * f * 2 * t)
        a = np.minimum(1.0, t / 1.2) * np.minimum(1.0, (secs - t) / 1.2).clip(0)
        return x * a
    if kind == "bass":
        x = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * f * 2 * t) + 0.15 * np.sin(2 * np.pi * f * 3 * t)
        return x * env(n, 0.01, 0.9)
    if kind == "bell":
        x = np.sin(2 * np.pi * f * t) + 0.4 * np.sin(2 * np.pi * f * 2.76 * t) + 0.2 * np.sin(2 * np.pi * f * 5.4 * t)
        return x * env(n, 0.002, 1.1)
    raise ValueError(kind)


def drum(kind: str) -> np.ndarray:
    rng = np.random.default_rng(7)
    if kind == "kick":
        n = int(0.35 * SR)
        t = np.arange(n) / SR
        f = 110 * np.exp(-t * 18) + 45
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)
    if kind == "hat":
        n = int(0.06 * SR)
        x = rng.standard_normal(n)
        x = np.diff(x, prepend=0)                     # brighter
        return 0.35 * x * np.exp(-np.arange(n) / SR * 70)
    if kind == "snap":
        n = int(0.15 * SR)
        x = rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 30)
        return 0.5 * np.convolve(x, np.ones(6) / 6, "same")
    raise ValueError(kind)


def place(buf: np.ndarray, x: np.ndarray, at: float, gain: float, pan: float = 0.0) -> None:
    i = int(at * SR)
    n = min(len(x), buf.shape[1] - i)
    if n <= 0:
        return
    buf[0, i:i + n] += x[:n] * gain * (1 - max(0.0, pan))
    buf[1, i:i + n] += x[:n] * gain * (1 + min(0.0, pan))


def compose(spec: dict) -> np.ndarray:
    bpm, bars = spec["bpm"], spec["bars"]
    beat = 60 / bpm
    bar = 4 * beat
    total = bars * bar
    buf = np.zeros((2, int((total + 4) * SR)))       # a tail for ringing notes, folded back for a seamless loop
    prog = spec["chords"]
    rng = np.random.default_rng(spec["seed"])
    for b in range(bars):
        root, kind = prog[b % len(prog)]
        notes = chord(root, kind, spec.get("octave", 3))
        t0 = b * bar
        if "pad" in spec["parts"]:
            for f in notes[:3]:
                place(buf, tone(f, bar + 0.3, "pad"), t0, 0.10)
        if "bass" in spec["parts"]:
            place(buf, tone(notes[0] / 2, bar, "bass"), t0, 0.22)
            if bpm > 80:
                place(buf, tone(notes[0] / 2, bar / 2, "bass"), t0 + 2 * beat, 0.15)
        arp = spec.get("arp")
        if arp:
            pattern = [0, 1, 2, 3, 2, 1, 2, 3] if arp == "up_down" else [0, 2, 1, 3, 2, 1, 3, 2]
            step = beat / 2
            for k in range(8):
                f = notes[pattern[k] % len(notes)] * 2
                place(buf, tone(f, 2.0, spec["lead"]), t0 + k * step + rng.uniform(0, 0.008),
                      spec.get("arp_gain", 0.11) * (1.0 if k % 2 == 0 else 0.8), pan=(-0.3 if k % 2 else 0.3))
        melody = spec.get("melody")
        if melody:
            for k, (deg, dur) in enumerate(melody[b % len(melody)]):
                if deg is None:
                    continue
                f = notes[deg % len(notes)] * (4 if deg < 4 else 8)
                place(buf, tone(f, 2.5, "bell" if spec["lead"] == "bell" else "piano"),
                      t0 + sum(d for _, d in melody[b % len(melody)][:k]) * beat, 0.07)
        if "drums" in spec["parts"]:
            for q in range(4):
                if q in (0, 2):
                    place(buf, drum("kick"), t0 + q * beat, 0.32)
                if q in (1, 3):
                    place(buf, drum("snap"), t0 + q * beat, 0.16)
                place(buf, drum("hat"), t0 + q * beat + beat / 2, 0.22, pan=0.2)
    n = int(total * SR)
    out = buf[:, :n].copy()
    out[:, :buf.shape[1] - n] += buf[:, n:]          # ringing tail wraps to the start: no click at the loop point
    out /= max(1e-6, np.abs(out).max()) / 0.8
    return out


TRACKS = [
    {"id": "soft_piano", "name": "Soft piano", "mood": "calm", "bpm": 72, "bars": 16, "seed": 1,
     "chords": [("C", "maj7"), ("A", "min7"), ("F", "maj7"), ("G", "sus2")], "parts": ["pad", "bass"],
     "arp": "up_down", "lead": "piano", "arp_gain": 0.12},
    {"id": "warm_glow", "name": "Warm glow", "mood": "calm", "bpm": 66, "bars": 16, "seed": 2,
     "chords": [("D", "maj"), ("B", "min"), ("G", "maj"), ("A", "sus2")], "parts": ["pad", "bass"],
     "lead": "bell", "melody": [[(2, 2), (1, 1), (0, 1)], [(None, 2), (3, 2)], [(1, 3), (2, 1)], [(0, 4)]]},
    {"id": "quiet_morning", "name": "Quiet morning", "mood": "calm", "bpm": 76, "bars": 16, "seed": 3,
     "chords": [("G", "maj"), ("E", "min7"), ("C", "maj7"), ("D", "sus2")], "parts": ["pad"],
     "arp": "spread", "lead": "pluck", "arp_gain": 0.13},
    {"id": "new_day", "name": "New day", "mood": "uplifting", "bpm": 96, "bars": 16, "seed": 4,
     "chords": [("C", "maj"), ("G", "maj"), ("A", "min"), ("F", "maj")], "parts": ["pad", "bass", "drums"],
     "arp": "up_down", "lead": "pluck", "arp_gain": 0.12},
    {"id": "bright_steps", "name": "Bright steps", "mood": "uplifting", "bpm": 104, "bars": 16, "seed": 5,
     "chords": [("D", "maj"), ("A", "maj"), ("B", "min"), ("G", "maj")], "parts": ["bass", "drums", "pad"],
     "arp": "spread", "lead": "piano", "arp_gain": 0.10},
    {"id": "steady_focus", "name": "Steady focus", "mood": "focus", "bpm": 84, "bars": 16, "seed": 6,
     "chords": [("A", "min7"), ("F", "maj7"), ("C", "maj7"), ("G", "maj")], "parts": ["pad", "bass", "drums"],
     "arp": "spread", "lead": "bell", "arp_gain": 0.08},
    {"id": "deep_thought", "name": "Deep thought", "mood": "focus", "bpm": 70, "bars": 16, "seed": 7,
     "chords": [("E", "min7"), ("C", "maj7"), ("G", "maj"), ("D", "sus2")], "parts": ["pad", "bass"],
     "arp": "up_down", "lead": "pluck", "arp_gain": 0.11},
]


def write(track: dict, dest: Path) -> float:
    audio = compose(track)
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "t.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((audio.T * 32767).astype("<i2").tobytes())
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-af",
                        "aecho=0.8:0.6:60|130:0.18|0.10,loudnorm=I=-16:TP=-1.5", "-c:a", "aac", "-b:a", "96k",
                        str(dest)], check=True)
    return round(audio.shape[1] / SR, 2)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    for t in TRACKS:
        secs = write(t, OUT / f"{t['id']}.m4a")
        manifest.append({"id": t["id"], "name": t["name"], "mood": t["mood"], "bpm": t["bpm"], "seconds": secs,
                         "file": f"{t['id']}.m4a",
                         "licence": "Original music composed by YourCounselor's own code (video/tools/"
                                    "compose_tracks.py); free to use in any video, no attribution needed."})
        print(t["id"], secs, file=sys.stderr)
    (OUT / "tracks.json").write_text(json.dumps({"tracks": manifest}, indent=1) + "\n")


if __name__ == "__main__":
    main()
