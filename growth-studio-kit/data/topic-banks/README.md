# Topic banks (Phase 1 seed data)

8 specialties x 150 topics = **1,200 core topics**. Each bank has 10 pillars of 15 topics.
Counsellors pick a topic; the script engine (`skills/script-engine.md`) turns it into an InstaViralX Reel
(hook, HPPC, 4 points with the 4th = the handout) and the handout engine builds the matching handout.

| File | Topics | Pillars | Sensitive |
|---|---|---|---|
| `ADD-addiction.csv` | 150 | 10 | 20 |
| `CAR-career.csv` | 150 | 10 | 6 |
| `CHD-child_adolescent.csv` | 150 | 10 | 9 |
| `CLN-clinical.csv` | 150 | 10 | 13 |
| `CNS-counselling.csv` | 150 | 10 | 3 |
| `REL-relationship.csv` | 150 | 10 | 6 |
| `SCH-school.csv` | 150 | 10 | 10 |
| `WRK-workplace.csv` | 150 | 10 | 9 |

## Columns

| Column | Meaning |
|---|---|
| `id` | Stable id, `CODE-NNN` (e.g. `REL-001`). Never reuse an id. |
| `specialty_id` | Matches `data/specialties.json` `id`. |
| `pillar` | Content pillar (theme) inside the specialty; used for filters and calendar balance. |
| `title` | Working topic title shown in the picker. |
| `audience` | Who the Reel speaks to (the counsellor's future clients, not psychologists). |
| `pain` | The audience pain the hook opens with. |
| `point_1` .. `point_4` | The 4 Reel points. `point_4` is always the most important one and leads into the handout ("Use a ..."). |
| `tool_type` | Handout core tool: template, checklist, worksheet, script, tracker or plan. |
| `keyword_suggestion` | Suggested CAPS comment keyword (3-10 letters, unique inside the specialty). The app must also keep it unique per counsellor: if the counsellor already used it, suggest a variant. |
| `sensitive` | `yes` = suicide, self-harm, abuse, trauma, addiction-withdrawal, overdose or similar. These topics: only storytelling, retention or hppc hooks; crisis resources (`rules/crisis-resources.json`) are added to the handout; never a "shocking" or "challenge" hook. |
| `hook_families` | Allowed hook families (semicolon list, from `data/hook-families.json`). |
| `languages` | Languages the engine may write in. |
| `status` | `draft` on import. **Only `reviewed` rows are shown to counsellors.** |
| `reviewed_by`, `reviewed_at` | Filled by the clinician reviewer in the admin panel (P1-14). |
| `version` | Bump when a reviewer edits the row. |

## Rules

- Every shipped row is `draft`. A qualified clinician must review each topic before it goes live (P1-03 review queue).
- Do not hand-edit the CSVs. Edit the source text in `tools/topic-bank-sources/<CODE>.txt` and run `python3 tools/build_banks.py`; it validates 4 points, the tool code, keyword format and duplicates.
- The admin panel can add more topics later (target about 1,000 per specialty over time); new rows follow the same columns and the same review rule.
- Topics are general education only. The engine never writes diagnosis, cure or guaranteed-result claims (see `rules/ethics-guard.md`).
