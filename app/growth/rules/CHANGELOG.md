# growth-studio — change log

## handout-engine 2.0, handout-grader 2.0 — 13 December 2026
**Approved by:** the owner (Fabeminds), from the owner's sample guides (Mind Manual 004 SPOT, 005 TIRED).

**Changed**
- Free guides are now the 3-page **Mind Manual**: concept in 60 seconds, why it matters now, the Reel's 4 ideas,
  one-line takeaway, the science honestly rated (contested / mixed / promising / strong, with references), where it
  shows up, spot it in yourself, the tool, quick win, worked example (fictional), myth vs fact, reflect.
- Section 06 is **Keep it handy** (a cut-out pocket card and "when to talk to a professional"); no 7-day plan.
- References: the engine must never invent a study and leaves a reference empty when unsure; the grader marks a
  doubtful reference down; the counsellor checks every reference before sharing.
- Guides use YourCounselor colours only, not the counsellor's Brand Kit colours.
- `schemas/handout.schema.json` rewritten; example in `examples/handout-SPOT.json`. Ethics Guard lists unchanged.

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
