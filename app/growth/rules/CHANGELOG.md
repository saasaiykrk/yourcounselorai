# growth-studio — change log

## "Your own topic": own-topic 1.0, script-engine 1.3, script-grader 1.3, guide-engine 3.3 — 27 December 2026
**Approved by:** the owner (Fabeminds): "a separate option to choose or mention any topic, say gaslighting or even
politics… same structure, same format, the 4 points and edit option", "any general topic in the same structured
way… psychology… humour… then the PDF also needs to be structured", and "build it" on the table of styles below.
**Changed:** beside Today's 5, a counsellor types any topic and chooses Psychology (insight, practical tips, story,
myth-busting, light and funny, for someone you care about) or General / trending (the psychology behind it, quick
tips or a list, news explained, my take, funny and relatable, trend reaction, story time) (`data/own-topic.json`).
The AI suggests a title and 4 points (`own-topic` skill, free; the AI safety gate counts it); the counsellor edits
and confirms them; the script (1 credit) and the free guide are built on them as for a bank topic. Funny and
relatable, trend reaction and story time come without a free guide ("Make a guide anyway" stays possible).
**Rules:** news facts come only from what the counsellor pastes (the AI doesn't know today's news; no names, numbers
or quotes beyond them); on politics, religion or a controversy the AI never takes a side, and a view is only the
counsellor's own ("Your view"); no diagnosing anyone, public figures included; humour never mocks a person, group or
condition and is switched off for sensitive topics (found by the AI and by plain code: suicide, self-harm, abuse,
violence, death, grief, eating disorders), which need a second confirmation, gentle hooks and the crisis line. The
identifier cleaner refuses client details in everything typed; every script and guide passes the Ethics Guard.

## guide-engine 3.2, guide-grader 3.1, guides in every script language — 27 December 2026
**Approved by:** the owner (Fabeminds): "I made 2 scripts in Marathi and they came out well, but the PDF is in English
only… fix it for other languages too", and "the PDF in the same language as the script, or the option to select
English".
**Changed:** a free guide now comes in its script's language by default (all 16 languages), and English can always be
chosen instead. Languages beyond English, Hindi and Hinglish carry `meaning_en` (the English meaning of every part,
never printed), which the Ethics Guard checks as well as the guide, exactly as scripts do; the grader fails a
`meaning_en` that leaves anything out. Each language prints its own fixed headings (`app/growth/guide_labels.py`,
app mechanics only; to be checked by a native speaker) and its own font. The crisis line and the disclaimer stay the
register's English wording for these languages until translations are approved (CLAUDE.md rule 8).

## guide-engine 3.1 — 26 December 2026
**Approved by:** the owner (Fabeminds): free guides from the counsellor's own scripts too, in Scale's daily pack
("1 PDF, from the AI or own script").
**Changed:** when `topic.own_script` is true, the guide finds its 4 points in the script's own words and uses only
ideas the script says (no new claims, numbers or sources). Plain code checks there are 4 short point titles and the
script's keyword; the Ethics Guard checks every field as for any guide, and the topic counts as sensitive. The
counsellor must have chosen a comment keyword, confirms "My take" and agrees before the PDF opens, as for every guide.

## Crisis lines outside India — 25 December 2026
Owner's decision: new `crisis-other-countries.md` (UK, USA, Canada, Australia, Singapore, Germany, France, UAE,
Saudi Arabia, Qatar; Bahrain, Kuwait and Oman with the emergency number only). Growth content uses the counsellor's
Brand Kit country; `ethics-guard.md` section 9 gains the "Other country" wording. India unchanged.

## script-engine 1.2, script-grader 1.2, 16 languages — 25 December 2026
**Approved by:** the owner (Fabeminds): "at least 10-15 top languages… German, French and Arabic also".
**Changed:** scripts can be written in Marathi, Gujarati, Bengali, Tamil, Telugu, Kannada, Malayalam, Punjabi, Urdu,
Odia, German, French and Arabic, as well as English, Hindi and Hinglish (`app/growth/languages.py`). For these, the
script also carries `meaning_en`, the English meaning of every line; the Ethics Guard checks it as well as the script,
and the grader fails a script whose meaning leaves anything out. Crisis lines, disclaimers and free guides stay in
English for these languages until the owner approves translations.

## script-engine 1.1, script-grader 1.1 — 25 December 2026
**Approved by:** the owner (Fabeminds): scripts must sound natural to speak ("One – set end times – fix a
non-negotiable hour…" read like an article).
**Changed:** Speakability now asks for spoken language: short one-breath sentences, everyday words, contractions,
"First, … Second, …" instead of "One –", and no dashes, colons or semicolons in spoken text (the old rule asked for
" – " between punch phrases). The grader scores the same and rewrites lines that sound written. Plain code also
turns any dash left in spoken lines into a pause the counsellor can say (`scripts.speakable`).

## reel-editor 1.0 — 19 December 2026
**Approved by:** the owner (Fabeminds): AI Reel Studio, "every video, recorded or uploaded, edited in a professional
way", 9+ on every parameter, and never invented claims (Yebook audit, video/docs/YEEBOOK_WORKFLOW_AUDIT.md).
**New:** `skills/reel-editor.md` and `schemas/reel-plan.schema.json`: the AI editor picks emphasis words, graphics
and the post caption from the counsellor's own spoken words (validated in video/reel/brain.py; Ethics Guard on all
text).

## guide-engine 3.0.1 — 14 December 2026
**Fixed:** a guide in another language than its script (e.g. a Hindi guide for an English script) carries the same
4 points translated; the server no longer requires the English titles word for word (found by the end-to-end check).

## guide-engine 3.0, guide-grader 3.0 — 13 December 2026
**Approved by:** the owner (Fabeminds): "ignore the current format", give variation options, 2-page rich content
woven around the topic with the outcome that the reader connects with the psychologist, the counsellor's own
branding and colours, a customisable booking box, and Hinglish, Hindi and regional languages.

**Changed**
- Replaces `handout-engine`/`handout-grader` 2.0 (the 3-page Mind Manual). Free guides are now 2 pages in 5 types
  (`schemas/guide-<type>.schema.json`: cheat_sheet, self_check, workbook, say_cards, myth_fact), told in one of 5
  angles (how-to, story, science, myth-busting, for someone you care about).
- Every guide: page 1 "this is me" (hook, the idea, not-alone line, the Reel's 4 points, the type's main part);
  page 2 "here's a way, and I'm here" (the tool, after-tool invitation, quick win, when to talk to a professional,
  what a first session is like, My take, booking box). No hard sell, fear or urgency (grader: `connection`).
- **My take** is drafted by the AI and must be confirmed or edited by the counsellor before the PDF.
- Sources: never invented; empty when unsure; the counsellor checks each one.
- Languages: English, Hinglish (Roman script) and Hindi (Devanagari), written natively. Regional languages wait for a
  reviewed crisis line and word lists. The crisis line and disclaimer still come only from the register.
- Examples: `examples/guide-<type>.json` and `examples/guide-cheat_sheet.hi.json` (Hindi: please have a native
  speaker check it and the Hindi/Hinglish labels in `guide_render.LABELS`). Ethics Guard lists unchanged.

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
