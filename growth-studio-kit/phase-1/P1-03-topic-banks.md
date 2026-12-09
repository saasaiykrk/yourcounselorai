# P1-03 Topic Banks + "Today's 5"

## Goal
Counsellors never face a blank page. Each specialty has a **clinician-reviewed bank of core topics**. Each core topic × 7 hook families × languages gives 1,000+ distinct Reel angles per specialty. Points 1-4 of every topic are **pre-approved clinical content**; the AI only writes hooks, wording, captions and handout layout around them. This keeps quality high and liability low.

## Shipped data
`data/topic-banks/<CODE>-<specialty_id>.csv` (e.g. `REL-relationship.csv`), 8 specialties, 150 core topics each (1,200 total) (see `data/topic-banks/README.md` for columns). Status of every shipped row = `draft`. **A clinician must review and mark rows `reviewed` before they appear to counsellors.**

## Import tool
- Admin screen "Topic banks": upload CSV → validate against `schemas/topic.schema.json` → upsert by `id` → show diff (new / changed / unchanged).
- Changing points of a reviewed row sets it back to `draft` and bumps `version`.
- Export CSV for offline clinician review.

## Clinician review queue (admin)
- List draft rows by specialty and pillar; view the 4 points, tool type, sensitive flag.
- Actions: Approve (status reviewed, reviewed_by, reviewed_at), Edit, Retire.
- Rows with `sensitive = yes` need a second confirmation tick: "Crisis line and safe-messaging rules apply".

## "Today's 5" rotation (daily job per counsellor)
1. Candidate pool = reviewed topics in the counsellor's specialties and languages.
2. Exclude topics the counsellor exported in the last 90 days.
3. Prefer pillars they have used least in the last 30 days (even coverage).
4. Mix: 3 evergreen + 1 "trending/seasonal" (admin-curated list, P1-14) + 1 "easy win" (tool_type checklist/template).
5. Suggest a hook family per topic, rotating so the same family is not suggested twice in a row; avoid the hook family used in their last Reel.
6. Cross-counsellor variety: when two counsellors in the **same city** pick the same topic within 7 days, the second one gets a different default hook family and is asked for a personal line.

## Personal line (anti-duplicate, pro-authenticity)
Before generating, ask one optional question tied to the topic, e.g. "In one line, what do you most often see in couples who fight about money?" The cleaner runs on it. It feeds the Proof beat. Without it, the Proof beat uses a cited fact or the counsellor's qualification only.

## Search
Full-text on title, pain and points; filters: pillar, tool type, language, sensitive.

## Acceptance checks
- [ ] Draft rows never appear to counsellors.
- [ ] Import rejects rows missing any of the 4 points or with a duplicate keyword inside a specialty.
- [ ] A counsellor does not see a topic they exported in the last 90 days in Today's 5.
- [ ] Sensitive topics are labelled in the picker.

## Claude Code prompt
```
Implement P1-03 from growth-studio-kit/phase-1/P1-03-topic-banks.md. Create growth_topics, the CSV import
with schema validation (schemas/topic.schema.json), the admin review queue, the daily Today's 5 job and the
Flutter topic picker with search and filters. Import every CSV in growth-studio-kit/data/topic-banks/ as
status=draft. Add tests for the rotation rules.
```
