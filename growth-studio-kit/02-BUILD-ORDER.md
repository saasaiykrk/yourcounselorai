# Build order

One step = one branch = one pull request. Run its acceptance checks before merging.

| Step | File | Delivers | Depends on |
|---|---|---|---|
| P1-01 | phase-1/P1-01-brand-kit.md | Brand Kit model, wizard, API | none |
| P1-02 | phase-1/P1-02-ai-core.md | Shared AI service: skill loader, JSON schema validation, cleaner, Ethics Guard, grader loop, usage log | P1-01 |
| P1-03 | phase-1/P1-03-topic-banks.md | Topic tables, import tool, clinician review queue, "Today's 5" | P1-02 |
| P1-04 | phase-1/P1-04-script-engine.md | Script generation + grading + editor screen | P1-03 |
| P1-05 | phase-1/P1-05-reel-studio.md | Teleprompter, recording, captions, render (developer's existing plan, Phase 1) | P1-04 |
| P1-06 | phase-1/P1-06-handout-engine.md | Handout JSON + PDF renderer service + preview | P1-04 |
| P1-07 | phase-1/P1-07-share-handoff.md | Copy caption, OS share, Open-in-AI deep links | P1-05, P1-06 |
| P1-08 | phase-1/P1-08-lead-page.md | Public lead page, lead capture, WhatsApp delivery, leads list | P1-06 |
| P1-09 | phase-1/P1-09-calendar-streaks.md | 24-Reel plan, reminders, streak | P1-04 |
| P1-10 | phase-1/P1-10-profile-wizard-results.md | Profile score + bios; weekly results + next-hook advice | P1-02 |
| P1-11 | phase-1/P1-11-gmb-coach.md | Google Business audit, rating tracker, enhancer, review/post drafts, monthly report | P1-02, P1-06 renderer |
| P1-12 | phase-1/P1-12-ethics-guard.md | Rules engine UI: warnings, blocks, disclaimer, crisis lines | P1-02 (build early, used everywhere) |
| P1-13 | phase-1/P1-13-onboarding-challenge.md | 15-minute first win + 30-day challenge | P1-01..P1-10 |
| P1-14 | phase-1/P1-14-admin-plans.md | Plans, limits, kill switches, topic review, costs dashboard | all |

Phase 2 (only when approved): P2-01 Meta posting, P2-02 comment-to-DM, P2-03 Google Business Profile API, P2-04 approvals checklists.

**Suggested release:** P1-01 → P1-08 + P1-12 = "Studio" beta for 20 counsellors. Then P1-09 → P1-11, P1-13, P1-14 = public launch.
