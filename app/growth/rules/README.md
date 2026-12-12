# Growth Studio rules (app/growth/rules/)

**Version 0.1.0** · approved by the owner (Fabeminds) on 11 December 2026.

Rules for counsellors' **marketing content** (reels, captions, free guides, lead pages, Google profile drafts). They are
not clinical instructions for consults. On the owner's decision they are owner-approved and do not wait for the
`clinician-reviewed` label: each counsellor, a registered professional, reviews and approves every piece of their own
content before it is exported, and the Ethics Guard runs on all of it. The server loads these files; they are never
sent to the app or shown on a public page.

## Files
- `ethics-guard.md`: the rules in words. Included in the generation prompts (later steps); the lists below were
  written from it.
- `guard-lists.json`: the same rules as phrase lists, patterns and limits for the deterministic check
  (`app/growth/guard.py`). English, Hindi and Hinglish.
- `platform-rules.md`: Instagram, Google Business Profile and WhatsApp limits.
- `CHANGELOG.md`: every change, with the reason.

## What still holds
- Crisis numbers are never written here. They come only from `skill/clinical-assist/references/crisis-resources.md`
  (CLAUDE.md rule 8); `app/growth/crisis.py` reads the register. A test fails if any file here carries a number that
  is not in the register.
- Never weaken a check to make content pass: add a failing test in `tests/test_growth_guard.py` first, then make the
  narrowest fix.
- Topic banks with clinical points (the 4 points of each topic) are a separate decision, taken in the topic-bank step.
