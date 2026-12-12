# growth-studio — change log

## v0.1.0 — 11 December 2026
**Approved by:** the owner (Fabeminds). Owner's decision: these are marketing-content rules, not clinical
instructions; they do not wait for the `clinician-reviewed` label, and each counsellor approves their own content
before export. Moved from `skill/growth-studio/` to `app/growth/rules/`.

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

**Worth a check by a Hindi speaker:** the Hindi and Hinglish phrase lists. Add misses as failing tests first.
