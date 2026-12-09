# YourCounselor Growth Studio: Developer Kit

**For:** the YourCounselor development team (Flutter app + web panel `app.yourcounselor.in/yc-app` + existing server)
**From:** Fabeminds product team
**Version:** 1.0, December 2026

## What you are building

A **Growth Studio** inside YourCounselor that helps counsellors and psychologists **grow their practice organically** on Instagram, Facebook, YouTube Shorts, WhatsApp and Google, without YourCounselor depending on Meta or Google approvals in Phase 1.

The counsellor never sees "prompts" or "skills". They pick a topic, record in their own voice, and get a finished Reel, a caption, a branded free handout (PDF) and a lead page. Everything clever runs **in the background on the server**, driven by the files in `skills/` and `rules/` of this kit.

The method behind it is our **InstaViralX** system (from the ViralX "Virality OS" training): HPPC scripts (Hook → Proof → Process/Promise → Call to action), 7 hook families, "4 points, the 4th is most important", one comment keyword per Reel that unlocks a free handout, and a 9.0/10 quality gate on every script and handout.

## Two phases

| Phase | What ships | Needs outside approval? |
|---|---|---|
| **Phase 1** (build now) | Brand Kit, Profile Wizard, Topic Banks, Script Engine, Teleprompter + Recording + Captions + Video render, Handout PDFs, Share handoff, Lead Page + leads, Calendar + streaks, Results loop, **GMB Coach** (Google Business audit, rating tracker, enhancer, review-reply and post drafts), Ethics Guard, Admin | **No.** Only a Google Maps Platform API key (Places API), which needs no review. |
| **Phase 2** (later, optional) | Direct posting to Instagram/Facebook (Meta), comment-to-DM, direct Google review replies/posts/profile edits (Google Business Profile API) | **Yes.** Meta Business Verification + App Review; Google Business Profile API access approval. |

Do **not** start Phase 2 work until the product owner says so.

## How to use this kit with Claude Code

1. Unzip this kit into your repository as a folder named `growth-studio-kit/` (do not commit secrets; this kit has none).
2. Open the repository in Claude Code.
3. Paste the **"First prompt"** below. It makes Claude read the kit and your codebase and write an implementation plan into `growth-studio-kit/PLAN.md` without changing code.
4. Review the plan. Then work through the steps in `phase-1/` **in order**, one step per branch / pull request. Each step file ends with a **"Claude Code prompt"** you can paste.
5. After each step, run the **acceptance checks** listed in that step file. Do not move on until they pass.
6. Keep the clinical safety rules: nothing ships until the **clinician-reviewed** files are signed off (see `rules/ethics-guard.md`).

### First prompt (paste into Claude Code)

```
Read growth-studio-kit/00-START-HERE.md, growth-studio-kit/01-ARCHITECTURE.md and every file in
growth-studio-kit/phase-1/, skills/, rules/, schemas/ and data/. Then study this repository: the Flutter
app, the web panel (/yc-app), the server, how Claude is already called, the identifier cleaner used for
consults, the existing skill/ folder and its clinician-reviewed label rule, scheduled jobs, storage,
auth, plans/admin settings and the privacy policy.

Write growth-studio-kit/PLAN.md: for each Phase 1 step, list the exact files you will add or change in
THIS repo, the database tables/collections, the server endpoints, the Flutter screens and widgets, and
anything in the kit that conflicts with how this repo already works (propose the fix). Do not write any
code yet. Do not touch Phase 2.
```

## Folder map

```
00-START-HERE.md            this file
01-ARCHITECTURE.md          modules, data model, endpoints, screens, background jobs, costs
02-BUILD-ORDER.md           the step list with dependencies and estimates
phase-1/                    P1-01 ... P1-14 step files (goal, screens, API, data, prompt, acceptance)
phase-2/                    P2-01 ... P2-04 (Meta + Google Business Profile API), for later
skills/                     background prompt files the server sends to Claude (never shown to users)
rules/                      ethics guard, platform rules, GMB audit rules (JSON), crisis resources
schemas/                    JSON schemas for every AI output and stored object
data/                       specialties, hook families, 8 topic banks (1,200 topics), 30-day challenge
reference/                  working reference code: handout PDF renderer (Python), sample outputs
tools/                      build_banks.py + topic-bank source text (edit these, then rebuild the CSVs)
LICENSES/                   licence notices for reused open-source rules
CHECKLISTS.md               QA, privacy, Play Store, launch checklists
```

## Non-negotiables

1. **No client information, ever.** Every script, caption, handout, review reply and post passes the existing identifier cleaner before it is shown or exported.
2. **Nothing is published by us.** In Phase 1 the counsellor always posts or pastes it themselves. In Phase 2 nothing posts without their final confirmation.
3. **Quality gate.** Scripts and handouts are scored by a second AI call against the scorecards in `skills/`. Average must be **9.0+** and **no line below 8**, otherwise regenerate (max 2 retries), then show the best version with its score.
4. **Ethics Guard** (`rules/ethics-guard.md`) runs on everything: no testimonials from clients, no requests to clients for reviews, no guarantees or "cure" claims, no diagnosis in content, crisis line on sensitive topics, review replies never confirm that a reviewer was a client.
5. **Never invent facts.** Credentials, numbers, results and prices come only from the counsellor's Brand Kit or a cited source.
6. **Mandatory disclaimer** on every handout (text in `rules/ethics-guard.md`).
