# P1-05 Reel Studio (record, captions, render)

This is **Phase 1 of the developer's own "Instagram Reel Studio" plan** (script → teleprompter → own-voice recording → captions → 9:16 MP4), now fed by the Script Engine. Keep the decisions already taken: counsellor's own voice only (no AI voices), English and Hindi (+ Hinglish), app and web panel.

## Teleprompter + recording
- Shows the **spoken lines** of the approved script, beat by beat, with beat labels hidden.
- Controls: speed slider, font size, mirror, 3-2-1 countdown, pause, restart beat.
- Record **video (front camera) or audio-only**:
  - Video mode (recommended for growth): face + voice, phone vertical.
  - Audio-only / faceless mode: voice over the studio's backgrounds or the counsellor's own photos.
- Upload option (from gallery) for people who film with another app.
- Filming tips card from the script's `filming_notes` (light, framing, mic).

## Captions
- Speech-to-text (transcribe only) → word timings → captions; editable.
- Burn-in style from brand colours; 2 lines max, 32 chars per line, safe zones (top 220 px and bottom 420 px of 1080x1920 kept clear for Instagram UI).

## Render (FFmpeg on Google Cloud, existing plan)
- 1080x1920 MP4, H.264, AAC, 30 fps, ≤ 90 s.
- Layers: recording or background + **on-screen label** (yellow box, from script) for the first 2 s + captions + numbered point pops (1-4) + end card: "Comment KEYWORD" + counsellor name + (sensitive topics) crisis line.
- Optional music: royalty-free library only, ducked under voice; default off.
- Output stored; deleted N days after export (admin setting).

## Acceptance checks
- [ ] Label visible in first 2 s; end card shows the keyword.
- [ ] Captions never cover the bottom 420 px.
- [ ] Sensitive topic end card shows the crisis line.
- [ ] Render works for both video and audio-only modes, EN and HI.

## Claude Code prompt
```
Implement P1-05 from growth-studio-kit/phase-1/P1-05-reel-studio.md, aligned with the existing Reel Studio
plan (teleprompter, own-voice recording, speech-to-text captions, FFmpeg 9:16 render on Google Cloud).
Feed it from approved growth_scripts. Add the on-screen label, point pops and keyword end card. Do not
add any Instagram API code (that is Phase 2).
```
