# Repository evaluation: AI Reel Studio (Phase 0)

Checked 18 December 2026 by shallow-cloning each repository and reading its licence file and recent commits.
**Functionality has not been run yet.** Each "adopt" below gets a hands-on test with real talking-head clips at
the start of Phase 1 before we rely on it.

Owner decisions (18 Dec 2026): **free and open-source only, no paid licences, no paid APIs** (Gemini, already in
use and paid for, is the only AI provider). We keep our own copies (vendored or forked) of anything we depend on,
and fix them ourselves if upstream slows down.

## Candidates from the build package

| Repository | What it really is (from the source) | Licence | Last commit | Verdict |
|---|---|---|---|---|
| OpenOrbitLabs/Vedit | Python + FFmpeg + Whisper editor for talking-head videos: cuts pauses/fillers/bad takes, captions, vertical reframing. 27 Python files. Optional OpenAI/ElevenLabs calls | MIT | 2026-11-13 | **Reuse modules** (take-detection, filler rules). Keep its paid-API paths off |
| Draggypy/raw-to-reel | Small, clean pipeline: transcribe → detect → cut → subtitle → render → **validate output**. 14 Python files | MIT | 2026-10-04 | **Foundation for the core cut engine** (adapt) |
| social-media-skills/video-editing-skill | An agent "skill" with documented cut rules, loudness targets (−14 LUFS) and editing styles | MIT | 2026-11-11 | **Borrow its rules** (no code dependency) |
| 0xsline/OpenChatCut | Large TypeScript editor app (≈3,000 files) wired to many paid AIs | **AGPL-3.0** | 2026-12-16 | **Reject.** Running AGPL code on our server obliges us to publish our source |
| remotion-dev/remotion | Best programmatic motion-graphics renderer | Remotion licence: free only for companies with ≤3 people; otherwise a recurring company licence | 2026-12-18 | **Reject** (owner: no licence fees) |
| FFmpeg/FFmpeg | Media engine: cut, join, filters, encode, loudness | LGPL/GPL depending on build (see licence notes) | active | **Adopt** |
| m-bain/whisperX | Word-level alignment of a transcript to audio | BSD-2 | 2026-11-21 | **Adopt** (alignment of speech to the approved script) |
| SYSTRAN/faster-whisper | Fast local Whisper transcription (CPU/GPU) | MIT | 2026-12-17 | **Adopt** (transcription) |
| comfyanonymous/ComfyUI | Image/video generation workflows | GPL-3.0 | — | **Not needed.** We never generate fake people/scenes |
| SWivid/F5-TTS | Voice synthesis | (code MIT; model weights non-commercial) | — | **Not needed.** We keep the counsellor's real voice |
| AcademySoftwareFoundation/OpenTimelineIO | Standard edit-decision-list format | Apache-2.0 | 2026-12-18 | **Adopt** for the reversible EDL |

## Better alternatives found

| Repository | Role | Licence | Last commit | Verdict |
|---|---|---|---|---|
| redotvideo/revideo | Motion-Canvas based renderer for animated scenes and captions; renders headless on a server | MIT | 2026-07-15 (slowing) | **Adopt as the graphics renderer, vendored copy** (replaces Remotion) |
| WyattBlue/auto-editor | Silence/motion-based cutting | Public domain (Unlicense) | 2026-12-17 | **Fallback** cutter and cross-check |
| unconv/captacity | Word-by-word caption burn-in | MIT | 2024-06-07 (stale) | Reference only |
| Rikorose/DeepFilterNet | Speech noise and echo removal | MIT / Apache-2.0 | to verify in Phase 1 | **Adopt** for "studio voice" (verify) |
| google-ai-edge/mediapipe | Face detection/tracking for vertical framing | Apache-2.0 | to verify in Phase 1 | **Adopt** for framing (verify) |

## Licence notes

- **FFmpeg:** the Debian/Ubuntu `ffmpeg` package is built with GPL parts (x264). Running it as a separate program on our
  server (not distributing it) does not oblige us to publish our code; we do not ship FFmpeg in the phone app.
- **Model weights are licensed separately from code.** Whisper weights are MIT. WhisperX alignment models
  (wav2vec2, per language) must each be checked; Hindi alignment model to be confirmed in Phase 1.
- **Stock media:** Pexels and Pixabay terms allow free commercial use without attribution; recheck the current terms,
  and keep a record (source URL, licence, date) for every clip used. Our own icon/scene library is preferred.
- **Fonts:** only OFL fonts (we already ship Noto, incl. Devanagari, in the Guides engine).

## Foundation decision

One pipeline, one timeline model, one renderer:
**RawToReel-style Python pipeline** (our own code, adapting its modules) → **faster-whisper + WhisperX** →
**OpenTimelineIO EDL** → **FFmpeg** for cuts/audio/encode → **Revideo** for the animated layers → FFmpeg final mux.
No second renderer, no full third-party editor app.

## Owner's additional list (19 Dec 2026)

| Project | Decision | Notes |
|---|---|---|
| Breakthrough/PySceneDetect (BSD-3) | **Adopt** (Phase 2) | Detect joined shots in uploads; avoid cutting across a camera change |
| opencv/opencv (Apache-2.0) | **Adopt** (Phase 3) | Frame analysis with MediaPipe: face position, free space for graphics, captions kept off faces |
| openai/whisper (MIT) | Backup only | faster-whisper runs the same weights faster |
| Zulko/moviepy (MIT) | **Skip** | Slower than FFmpeg directly; nothing it adds that we need |
| facebookresearch/sam2 (code Apache-2.0; check checkpoint terms) | Later, optional | Needs a GPU; only for "words behind the head" effects |
| WhisperX diarisation (pyannote) | Optional | Reels have one speaker; pyannote models are gated on Hugging Face |

## Phase 1 status (verified)

- faster-whisper 1.2.1 runs in CI (`video` job): real speech transcribed (base.en), trimmed and passing every
  quality check. Model download needs huggingface.co (allowed in CI; a `yourcounselorai` cloud environment with
  Hugging Face access was created for future sessions).
- FFmpeg 6.1 (Ubuntu build) renders all tests locally; a real 48 s phone recording levelled to −14.0 LUFS, peak −2.8 dBTP.
