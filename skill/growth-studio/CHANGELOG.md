# growth-studio — change log

## v0.1.0 — draft (not released)
**Owner:** Clinical Safety Officer, Fabeminds Counselling Services (*name to be assigned*)
**Status:** draft — needs clinician review (`clinician-reviewed` label). Growth Studio stays switched off for
counsellors until it is reviewed.

**Why:** Growth Studio step P1-12 (the Ethics Guard). Every script, caption, handout, lead page, Google
description, Google post and review reply is checked against these rules before it is shown or exported.

**Added**
- `rules/ethics-guard.md`, adapted from the Fabeminds Growth Studio kit (growth-studio-kit/rules/ethics-guard.md):
  crisis lines now come from the existing register (`skill/clinical-assist/references/crisis-resources.md`) instead
  of the kit's own list; "Childline" is named **Child Helpline 1098** as the register says; the disclaimer and
  footer carry `{crisis_line}`, filled from the register.
- `rules/guard-lists.json`: blocked phrases (testimonials, cure and guarantee claims, review replies that imply a
  therapy relationship, diagnosing the viewer, "committed suicide"), warnings (unsourced statistics, superlatives,
  dual-relationship invitations), Hindi and Hinglish variants, length limits, and which fields must carry the
  crisis line on sensitive topics.
- `rules/platform-rules.md`, from the kit, unchanged.

**For the reviewer:** please check the phrase lists (especially the Hindi and Hinglish ones), the sensitive-topic
rules and the disclaimer wording.
