# Editorial intelligence spec: the "AI editor brain" (Phase 0)

The brain reads what the counsellor said and decides how each moment is shown. It **never changes or adds words**,
never invents facts, and every decision is stored in the edit list so the counsellor can undo it.

## Inputs

- Word-level transcript (faster-whisper, aligned with WhisperX), with confidence per word.
- The **approved script** when the video came from our teleprompter (Growth Studio). It is the reference for caption
  spelling and for "was anything important cut?". Uploads without a script use the transcript plus the counsellor's
  spelling check.
- Style, caption language, caption style, end-card choice, Brand Kit (name, colours, photo, handle, booking link).
- Optional notes and "names to spell right".

## Output: the editorial plan (JSON, versioned)

```json
{ "version": 1, "hook": {"scene": 1, "title_words": [3, 7]},
  "scenes": [
    { "id": 1, "start": 0.00, "end": 4.10, "role": "hook",
      "emphasis_words": [5], "title": "Looking for a pen?",
      "visual": {"kind": "speaker_punch_in", "asset": null},
      "speaker_on_screen": true, "confidence": 0.92, "reason": "Opening question" } ],
  "cuts":  [ { "start": 4.10, "end": 4.85, "kind": "pause", "words_removed": [] } ],
  "end_card": {"ask": "follow", "handle": "@name"},
  "post_caption": "…", "flags": ["low_confidence_word:12"] }
```

`role` is one of: hook, key point, example, story, emotion, takeaway, call to action, filler.
`visual.kind` is chosen from **our own scene library only** (icon list, steps, comparison, checklist, quote card,
keyword pop, speaker punch-in, speaker + side graphic, B-roll from licensed stock with source recorded).

## How it decides (Gemini, already in use)

1. **Scenes by meaning, not time.** Split at sentence and idea boundaries; no fixed-length scenes; long videos are
   processed in chunks that overlap by one sentence so ideas are not split.
2. **Hook:** the strongest of the first 3 sentences becomes the opening title (counsellor's own words), with a
   punch-in in the first second.
3. **Emphasis:** 1–2 words per sentence get highlighted captions; never more than one keyword pop per 3 seconds.
4. **Visual choice:** a graphic only when it clarifies the idea (steps → step list, comparison → two columns).
   Otherwise the speaker stays full-frame with restrained text. Speaker on screen at least 70% of the runtime.
5. **Cuts:** silences, false starts, repeated takes (the later, complete take is kept), and fillers only when
   confidence is high. A cut may never remove a content word without being shown to the counsellor for approval.
6. **Post caption** is a summary of what was said, plus neutral hashtags. No new claims.

## Hard rules (ethics)

- No numbers, ratings, reviews, testimonials, guarantees, success rates or "thousands helped" unless the counsellor
  said them, and even then the Ethics Guard decides.
- Every title, graphic label, end-card text and post caption passes `app/growth/guard.py` before rendering.
  A blocked item falls back to plain captions for that scene.
- No client information. Uploads require the tick "No client appears or is named in this video".
- Crisis numbers, if ever shown, only from the crisis register.
- No fake people, places or events; no AI-generated faces or voices.

## Quality checks before delivery

Speech coverage vs transcript/script ≥ 98% of content words kept; no cut inside a word (±40 ms of word boundaries);
A/V sync drift < 40 ms; captions inside the Instagram safe area; loudness −14 ± 1 LUFS, true peak ≤ −1 dBTP;
no black frames; guard passed on all text. Any failure → fix automatically or flag for the counsellor.
