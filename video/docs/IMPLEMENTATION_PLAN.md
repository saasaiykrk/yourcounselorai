# AI Reel Studio: implementation plan (Phase 0, for approval)

## Decisions so far (owner, 18 Dec 2026)

- Free and open-source tools only, with our own copies; no licence fees, no paid APIs (Gemini already in use).
- Lives in this repo under `video/`, deployed as its **own Cloud Run service**, with an API that YourCounselor,
  Fabeminds and XCogniSAAS can call.
- Counsellors can edit **any upload up to 3 minutes** (not only teleprompter recordings).
- Price: **₹25 per edited reel**, paid in-app through Razorpay (same as Growth packs). Estimated cost to us
  ₹2–5 per reel (CPU render + Gemini). Tweak pricing: to decide.
- Target: **9+ out of 10 on every area** in the Yebook scorecard, proven side by side before release.

## Architecture

```
Flutter app / web panel ──► main API (app.yourcounselor.in)  ─ auth, credits/payment, Ethics Guard, Brand Kit
                                   │ signed upload URL, job id
                                   ▼
                       Cloud Storage (raw kept immutable, 7-day retention, configurable)
                                   │
                       video worker (Cloud Run job, separate service)
   inspect (ffprobe) → transcribe (faster-whisper) → align (WhisperX) → spelling check (counsellor)
   → editor brain (Gemini, editorial plan) → guard all text → EDL (OpenTimelineIO)
   → audio (DeepFilterNet, EQ, loudnorm −14 LUFS) → cut + reframe (FFmpeg, MediaPipe)
   → animated layers (Revideo) → mux, QC checks → 1080p, 720p, cover JPG, post caption
```

Job state in Postgres (new migration): project, versions, EDL, plan, status steps, error, cost. Background jobs with
retries; long videos in overlapping chunks. Only the counsellor (and admins for counts) can see a job.

## Phases

| Phase | Scope | Estimate |
|---|---|---|
| 1 Core engine | Upload (signed URL), inspect, transcribe, align, pause/retake cuts, EDL, basic vertical render with captions, QC checks; tested on 15 s, 60 s, 3 min | ~1.5 weeks |
| 2 Editor brain | Scene roles, hook, emphasis, visual choices, guard on all text, post caption | ~1 week |
| 3 Visual storytelling | Our scene library (~40 scenes) in Revideo, Brand Kit colours, punch-ins, transitions, licensed B-roll with records | ~2 weeks |
| 4 Finishing | Studio voice, loudness, optional music with ducking, 6 caption styles, end cards, cover photo | ~1 week |
| 5 App | Growth tab "Edit a reel": upload/record → style → captions → end card → spelling check → progress → preview → tweak → download | ~1 week |
| 6 Production | Payments (₹25), limits, retention, monitoring, admin counts, docs | ~0.5 week |
| 7 Benchmark | 5 recordings through Yebook and ours; owner + Claude score every area; release only at 9+ everywhere | ~0.5 week |

A first usable version (Phases 1, 2 and 4 basics + app) is possible in about 2–3 weeks; 9+ graphics needs Phase 3.

## Infrastructure (estimates, to be measured in Phase 1)

CPU Cloud Run job, 4 vCPU / 8 GB, about 2–4 min for a 60 s reel; Whisper "small"/"medium" on CPU. GPU only if
3-minute jobs are too slow. Storage: raw + outputs deleted after 7 days.

## Rules we keep (from CLAUDE.md and the build package)

Originals immutable; no silent word removal; every edit reversible (EDL versions); semantic scenes; chunked long
videos; A/V sync; licences recorded; no paid APIs; tests for every step; no claims without measurement; Ethics Guard
on every piece of text; no client information; identifier values never logged.

## Open questions for the owner

1. Tweak price (free once, then ₹10–15?).
2. Which 4–6 styles first (suggest: Clean Explainer, Calm Story, Warm Counsellor, Bold Insight)?
3. Hindi/Hinglish captions in the first release, or English first?

**Approval needed to start Phase 1.**

## Status (19 Dec 2026)

| Phase | Status |
|---|---|
| 0 Research and plan | Done |
| 1 Engine foundation: transcribe, reversible cuts, captions, audio, jobs, API | Done (merged) |
| 2 Footage understanding: source type (with confidence), quality warnings, face position and shot size, output shapes 9:16 / 16:9 / 1:1 / 4:5 / original (default), face-aware crop or blur fill, punch-ins, script comparison, listed spellings, spelling-check step, 24-hour retention, Done | Done |
| 3 Graphics: 8 caption styles; 12 components (title, keyword, counter, steps, comparison, quote, question, definition, progress, callout, lower third, end card) | Done (first set; more later) |
| 4 AI editor brain: Gemini plan by word index, validated (spoken words only, said numbers only, preset components, intensity density), Ethics Guard, rule-based fallback; 6 presets × 3 intensities; post caption | Done (real Gemini not yet run; tested with fakes) |
| 5 Finishing: voice presence + de-esser, original synthesised music (calm/uplifting/focus) ducked under the voice, synthesised sound effects (restrained), gentle colour correction, logo, cover on the hook, a music-free copy for Instagram music | Done |
| 6 App + payment (₹25) and switch-on | |
| 7 Advanced (podcast, screen, multi-camera), 9+ benchmark, SaaS hardening | |
