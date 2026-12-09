# P1-14 Admin, Plans and Limits

## Settings (admin panel)
- **Feature switches**: Growth Studio on/off globally and per plan (default off until switched on, as in the original plan); GMB Coach on/off; "Made with YourCounselor" footer per plan.
- **Monthly limits per plan**: scripts, handouts, video renders, GMB audits, screenshot reads. Show remaining counts to counsellors.
- **Topic banks**: import, review queue, retire (P1-03); trending/seasonal list with dates.
- **Skill files**: show loaded versions; reload without deploy (if the repo supports it).
- **Kill switches**: pause all generation (e.g. model incident), pause Places API calls (billing), pause public lead pages.
- **Costs dashboard**: tokens, renders, Places calls, per plan and per counsellor (from growth_usage).
- **Retention**: rendered video retention days (default 14), screenshot deletion (immediate after parse).

## Suggested plan mapping (owner to confirm)
| Plan | Growth Studio |
|---|---|
| Learn (free / trial) | 4 scripts + handouts per month, no video render, GMB audit once |
| Practice | 20 scripts, 12 renders, lead page, monthly GMB report |
| Scale | Unlimited fair use (e.g. 60 scripts, 30 renders), weekly GMB audit, priority rendering |

## Acceptance checks
- [ ] Limits enforced server-side with clear messages in the app.
- [ ] Kill switch stops new jobs within 1 minute.

## Claude Code prompt
```
Implement P1-14 from growth-studio-kit/phase-1/P1-14-admin-plans.md in the existing admin pricing settings:
switches, per-plan limits, topic-bank admin, kill switches, costs dashboard and retention settings.
```
