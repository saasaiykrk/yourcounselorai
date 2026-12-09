# P1-09 Calendar + Streaks

## Goal
Consistency beats talent. InstaViralX cadence is **6 Reels a week × 4 weeks = 24**. Most counsellors will manage 3 a week; let them choose and keep them going.

## Features
- **Plan my month**: choose cadence (2, 3, 4 or 6 per week) and days → the app fills the calendar from Today's 5 logic, balancing hook families and pillars (no same hook family on consecutive posts; at least 4 different families per month).
- **Batch day** suggestion (InstaViralX weekend batching): pick one day to script and record 3-4 Reels.
- Statuses: planned → scripted → recorded → posted / skipped.
- **Streak**: consecutive planned posts done (skips break it; one "freeze" per month).
- **Reminders**: day before ("Tomorrow: PLAN Reel, 4 minutes to record"), morning-of, weekly summary. Push + email (existing services).
- **Festival/awareness days** (admin list): World Mental Health Day (10 Oct), Suicide Prevention Day (10 Sep, safe-messaging rules), exam season, Valentine's week (relationship), New Year, Diwali family stress, etc.

## Acceptance checks
- [ ] A 3/week plan for a month has 12-13 slots with ≥ 4 hook families.
- [ ] Reminders are sent at the counsellor's local time.
- [ ] Marking posted updates streak and growth home.

## Claude Code prompt
```
Implement P1-09 from growth-studio-kit/phase-1/P1-09-calendar-streaks.md: growth_calendar, the plan-my-month
generator, statuses, streak logic with monthly freeze, reminders via existing push/email, and the Flutter
calendar screen.
```
