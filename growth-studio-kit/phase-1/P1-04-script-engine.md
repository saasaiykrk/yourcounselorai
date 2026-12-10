# P1-04 Script Engine

## Goal
Turn one reviewed topic into a 9+/10 Reel script in the counsellor's voice and language, following InstaViralX (HPPC, hook families, 4 points with the 4th most important, one comment keyword).

## Inputs
`{topic (full row), hook_family, language, brand_kit_summary, personal_line?, length_seconds: 30-50}`

## Background files
- `skills/script-engine.md` (system prompt) → output must match `schemas/script.schema.json`
- `skills/script-grader.md` → `schemas/score.schema.json`
- `rules/ethics-guard.md`, `data/hook-families.json`

## Flow
1. Validate brand kit + topic status reviewed.
2. Clean personal line.
3. `generate(script-engine)` → JSON.
4. Ethics Guard (deterministic + AI). Blocks → regenerate with the block reason (counts as a retry).
5. `gradeAndImprove(script-grader)`.
6. Save `growth_scripts` (draft) with score.
7. Return to app.

## Screen: Script view
- Hook options (3) as radio cards; the chosen one updates beat H.
- Beat table: H / P / P / C with Spoken line, Visual/shot, On-screen text. Each cell editable.
- Chips: hook family, language, length estimate (words ÷ 2.5 per second), keyword, score (tap → score card).
- Caption block (first line with keyword, body, hashtags), pinned comment, DM reply text (copy buttons).
- Buttons: Regenerate hooks / Regenerate script / Change hook family / Approve → goes to Record.
- If the counsellor edits text, re-run the cleaner + deterministic ethics checks on save (no re-grading).

## Keyword rules
- One word, CAPS, 3-10 letters, unique per counsellor (check `growth_handouts`). If the topic's suggested keyword is taken, the engine proposes an alternative.

## Acceptance checks
- [ ] 20 sample generations across 4 specialties all return valid JSON and score ≥ 9.0 average (log failures).
- [ ] Sensitive topic → caption and on-screen end card include the crisis line from `rules/crisis-resources.json`.
- [ ] Script never contains a guarantee ("will cure", "100%"), a diagnosis of the viewer, or a client story.
- [ ] Hindi and Hinglish outputs are natural (spot-check by a native speaker).

## Claude Code prompt
```
Implement P1-04 from growth-studio-kit/phase-1/P1-04-script-engine.md using the AI core from P1-02.
Use skills/script-engine.md, skills/script-grader.md, schemas/script.schema.json and
schemas/score.schema.json. Build POST /growth/scripts, regenerate and approve endpoints, and the Flutter
Script view. Add an evaluation script that generates 20 samples across specialties and prints scores.
```
