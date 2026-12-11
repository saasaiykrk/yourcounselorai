---
name: "growth-studio"
version: 0.1.0
status: DRAFT, needs clinician review (clinician-reviewed label) before Growth Studio is switched on for counsellors
---

# Growth Studio: reviewed content rules

Background files for YourCounselor's Growth Studio (growth-studio-kit/, PLAN.md): the rules every piece of
counsellor marketing content must follow. The server loads them; they are never sent to the app or shown on a
public page. Under CLAUDE.md rule 4 they are clinical content: any change needs the `clinician-reviewed` label and
an entry in `CHANGELOG.md`.

| Skill version | Released | Owner | Next review |
|---|---|---|---|
| **0.1.0** (draft) | not released | Clinical Safety Officer, Fabeminds Counselling Services (*name to be assigned*) | on release, then every 6 months |

## Files
- `rules/ethics-guard.md`: the Ethics Guard rules, in words. Included in every generation prompt (later steps) and
  the source the lists below were written from.
- `rules/guard-lists.json`: the same rules as phrase lists, patterns and limits, used by the server's deterministic
  check (`app/growth/guard.py`). English, Hindi and Hinglish.
- `rules/platform-rules.md`: Instagram, Google Business Profile and WhatsApp limits the content must respect.

## Crisis numbers
Never written here. They come only from `skill/clinical-assist/references/crisis-resources.md` (CLAUDE.md rule 8):
`app/growth/crisis.py` reads the register and builds the crisis line, the handout disclaimer and the lead-page
footer from it. A test fails if growth text carries a number that is not in the register.
