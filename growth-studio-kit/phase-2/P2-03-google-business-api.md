# P2-03 Google Business Profile API (direct replies, posts, edits, search terms)

Reference: the open-source "GBP Autopilot" approach (MIT, see LICENSES/gbp-autopilot-MIT.txt): audit 57 rules,
fix description/holiday hours, reply to reviews, post weekly, watch for Google-made changes, search-term
coverage. Everything that writes is a dry run first, with before/after shown; low-star replies held for a human.

## Approvals
1. Google Cloud project; enable: My Business Business Information API, Account Management API, Business
   Profile Performance API, legacy Google My Business API (reviews, posts, media), Q&A / Place Actions if needed.
2. Apply for Business Profile API access (Google form); approval takes days to weeks.
3. OAuth consent screen: publish it (in Testing mode refresh tokens expire after 7 days).

## Build
- "Connect Google" OAuth (scope business.manage), encrypted refresh token, location picker.
- Replace "Copy & open Google" with "Post reply" / "Publish post" / "Update description" buttons, each with a
  before/after confirmation screen. Ethics Guard still runs; low-star review replies require an extra
  confirmation.
- Performance API: monthly search terms → "terms your profile never mentions" → service suggestions.
- Change watch: weekly fingerprint of the profile; alert when Google or a third party edits it.
- Audit upgrade: rules that were "You confirm" become "Checked automatically" (description, posts, replies,
  attributes, secondary categories, claimed status).

## Claude Code prompt
```
Implement P2-03 from growth-studio-kit/phase-2/P2-03-google-business-api.md: OAuth connect, location picker,
confirmed write actions for review replies, posts and description, performance search terms, change watch,
and audit rules switching from counsellor-confirmed to automatic. Use the current Google Business Profile
API docs at build time.
```
