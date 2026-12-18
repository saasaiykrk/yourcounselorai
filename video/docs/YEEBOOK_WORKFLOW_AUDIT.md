# Yebook Reels: observable workflow audit (Phase 0)

Source of evidence: the owner's own run on yebook.in/reels on 19 Dec 2026 (screenshots) and the raw and
output files of that run. Yebook's internal implementation is unknown; everything below is what can be seen or measured.

## Workflow (as observed)

1. Upload a video.
2. **Style** ("Pick a vibe": sets colours, pace, graphics, sounds), 11 options: Clean Explainer, Hype Punch,
   Calm Story, Noor, News Desk, Desi Masti, Midnight Premium, Explainer Doc, Dark Cinematic, Sketch Flow, Layer Cut.
3. **Caption language**: Hinglish / Hindi / English (auto-detected: "we heard English").
4. **Caption style**: Bold (boxed words), Clean (outline, suggested for English), Calm, Highlight (each word lights up),
   One Word, Subtitle.
5. **Instagram handle** (3-second follow animation) and **end card asks to**: Follow / Comment / Share / Save / none.
6. **Studio voice** toggle (noise and room-echo removal), **Custom colours** (brand colours).
7. **Notes for the editor** and **Names and words to spell right** (optional).
8. Payment ₹29 (not needed for us: we charge in-app).
9. Progress page with a private link (kept 7 days): Video received → Payment → Transcribing → Polishing spellings →
   **Your spelling check** (editable transcript lines with timestamps; auto-continues after 10 min) →
   Choosing the hook and strongest lines → Trimming pauses and retakes → Rendering in full HD → Checking sound and
   picture → Ready.
10. Result: Download 1080p, 720p, cover photo JPG, a generated **post caption with hashtags**, and **paid tweaks
    (₹19 each)** requested in plain language ("ending thoda chhota karo", "0:08 pe naam ki spelling").

Time taken: 2 min 26 s for a 48 s video.

## Measured output (same run)

| | Raw upload | Yebook output |
|---|---|---|
| Duration | 47.9 s | 41.8 s |
| Video | 640×360 landscape, 25 fps | 1080×1920 vertical, 30 fps |
| Loudness (EBU R128) | −19.2 LUFS, LRA 4.9 LU, peak −3.3 dBFS | −16.4 LUFS, LRA 2.8 LU, peak −4.3 dBFS |
| Pauses > 0.4 s (−35 dB) | 11 | 4 |

Visual structure (frames every 2 s): speaker in a box in the top ~40%, a title beneath ("THE SEARCH", "THE BEST PEN"),
captions near the bottom; about **half the runtime is full-screen graphic scenes** (pen icon, trophy, target,
lock-and-key, 5-star rating, rows of people icons); a "Comment" end card.

## Scores (out of 10)

| Area | Score | Evidence |
|---|---|---|
| Speech kept / meaning | 7 | 6 s removed; sensible from frames; not verified by listening |
| Pause trimming / pacing | 8 | Pauses 11 → 4 |
| Captions | 7 | Clean, keyword colour, spelling check; small |
| Titles / headlines | 6 | Punchy but some exaggerate |
| Graphics / animations | 8 | Professional and topic-matched |
| **Honesty of visuals** | **3** | Invented claims: "GUARANTEED SUCCESS", a **5.0/5 rating chart**, "THOUSANDS HELPED", and a post caption "I have worked with thousands of successful people". None of this was said |
| Framing / picture | 5 | Face small; 360p upscaled looks soft; speaker off-screen about half the time |
| Audio | 7 | Louder and more even; below the −14 LUFS reels norm |
| Hook (first 3 s) | 6 | Spoken question; no strong visual hook |
| End card | 8 | Clear |
| Workflow | 9 | Simple, guided, spelling check, live progress |
| Speed | 9 | Under 2.5 min |
| **Overall** | **7** | |

## What we adopt, avoid, and beat

- **Adopt:** the step flow (style → caption language → caption style → end card → brand colours → notes and names),
  the editable transcript check before render, the named progress steps, the cover photo and post caption,
  1080p/720p downloads, plain-language tweaks.
- **Avoid:** invented numbers, ratings, guarantees, testimonials, "thousands helped". For counsellors these break
  professional ethics (RCI) and our Ethics Guard. Every title, graphic label and post caption must come from what the
  counsellor actually said and must pass `app/growth/guard.py`.
- **Beat:** honesty (10 by design); framing (record 1080p vertical in our teleprompter, face tracked, speaker on screen
  ≥70% of the time); captions from the approved script; audio at −14 LUFS with noise removal.

## Limits of this audit

One run, one style (Newsroom/Clean). Phase 7 repeats the comparison on 5 recordings and several styles.
