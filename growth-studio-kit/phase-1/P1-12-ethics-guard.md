# P1-12 Ethics Guard (build early; used by every feature)

## Goal
Protect the counsellor's licence and YourCounselor's reputation. Rules in `rules/ethics-guard.md` (clinician-reviewed before release), crisis lines in `rules/crisis-resources.json`, platform limits in `rules/platform-rules.md`.

## Implementation
1. **Deterministic layer** (fast, server):
   - Blocked phrase lists (section 2 and 3 of the rules), case-insensitive, English + Hindi + Hinglish variants; word boundaries.
   - Length limits (bio 150, GMB description 750, GMB post 1,500, caption 2,200).
   - Regex: phone numbers in GMB posts; URLs in GMB description; numbers like "100%" or "guarantee".
   - Sensitive topic → crisis line present in caption, end card and handout panel.
   - Disclaimer present in handout JSON.
2. **AI layer**: included in every generation system prompt; plus a final check call for scripts and handouts (cheap model) returning `{block, warnings[]}`.
3. **Identifier cleaner** (existing) on inputs and outputs.
4. **UI**: red banner for blocks (with the fix), yellow chips for warnings; export disabled while blocked; counsellor edits re-run the deterministic layer.
5. **Audit log**: rule id, action (blocked/warned/overridden), timestamp. Warnings can be dismissed; blocks cannot.

## Acceptance checks
- [ ] Unit tests: each blocked phrase in section 2 is caught in a review reply; "cure" and "guaranteed" caught in a script; phone number caught in a GMB post.
- [ ] A sensitive topic cannot be exported without the crisis line.
- [ ] Handout without disclaimer fails validation.
- [ ] Rules file version is logged on every generation.

## Claude Code prompt
```
Implement P1-12 from growth-studio-kit/phase-1/P1-12-ethics-guard.md as a shared server module used by
P1-04, P1-06, P1-08, P1-10 and P1-11, with the deterministic checks, the AI check, UI states for block and
warn, and unit tests built from the phrase lists in rules/ethics-guard.md.
```
