# Architecture

Stack-neutral: adapt names to the repository (Claude Code will map these to your server language, database and Flutter structure in `PLAN.md`).

## 1. Modules

| # | Module | Counsellor sees | Runs in background |
|---|---|---|---|
| M1 | **Brand Kit** | One-time setup form | Stored profile used by every generator |
| M2 | **Profile Wizard** | Score of their Instagram profile, 3 bios, photo tips | `skills/profile-wizard.md`, `skills/insights-reader.md` (screenshot reading) |
| M3 | **Topic Banks** | "Today's 5 topics" + search by specialty | Clinician-reviewed topic rows in `data/` format |
| M4 | **Script Engine** | Script, caption, hooks, score | `skills/script-engine.md` + `skills/script-grader.md` |
| M5 | **Reel Studio** | Teleprompter, record/upload, captions, preview, MP4 | Speech-to-text, FFmpeg renderer (developer's existing plan, Phase 1 of it) |
| M6 | **Handout Engine** | Branded 2-3 page PDF preview | `skills/handout-engine.md` + `skills/handout-grader.md` + PDF renderer service |
| M7 | **Share Handoff** | "Share to Instagram / Facebook / YouTube / WhatsApp", "Open in ChatGPT / Gemini / Canva" | Clipboard + OS share sheet + deep links; no API |
| M8 | **Lead Page + Leads** | Public page `yourcounselor.in/c/<slug>` with their free guides; lead list | Lead capture, WhatsApp delivery link, booking link |
| M9 | **Calendar + Streaks** | 24-Reel monthly plan, reminders, streak | Scheduled job for reminders (in-app push / email) |
| M10 | **Results Loop** | Weekly numbers or screenshot → next-hook advice | `skills/insights-reader.md`, `skills/next-hook-advisor.md` |
| M11 | **GMB Coach** | Audit score, rating tracker, profile enhancer, review-reply and post drafts, monthly PDF | Places API, website check, `rules/gmb-audit-rules.json`, `skills/gmb-writer.md` |
| M12 | **Ethics Guard** | Warnings before export | `rules/ethics-guard.md` + identifier cleaner |
| M13 | **Admin** | (Admin only) plans, limits, topic review queue, kill switches | Admin settings |

## 2. Data model (tables / collections)

Field lists are minimums; JSON shapes are in `schemas/`.

- `growth_brand_kits` (1 per counsellor): display_name, qualification (free text, counsellor-entered), registration_no (optional, e.g. RCI CRR), specialty_ids[], languages[], city, photo_url, logo_url (optional), colour_primary, colour_accent, whatsapp_number, booking_url (defaults to their YC booking page if on Practice plan), website_url, instagram_handle, facebook_url, youtube_url, google_maps_url, google_place_id, offer_text (e.g. "Free 15-minute discovery call"), tone (warm/professional/casual), must_say[], never_say[], created_at, updated_at.
- `growth_topics`: see `schemas/topic.schema.json` (specialty_id, pillar, title, audience, pain, points[4], tool_type, keyword_suggestion, sensitive, crisis_required, hook_families[], languages[], status draft|reviewed|retired, reviewed_by, reviewed_at, version).
- `growth_scripts`: counsellor_id, topic_id, hook_family, language, json (schemas/script.schema.json), score_json, status draft|approved|exported, created_at.
- `growth_handouts`: counsellor_id, script_id, keyword, json (schemas/handout.schema.json), pdf_url, score_json, status, created_at. Keyword unique per counsellor.
- `growth_reels`: counsellor_id, script_id, audio_url, captions_json, video_url, render_status, exported_at, shared_to[] (self-reported), deleted_after (video retention).
- `growth_leads`: counsellor_id, handout_id, name, whatsapp/email, consent (bool + text + timestamp), source (lead_page|manual), status new|contacted|booked|client|closed, created_at. **Leads are prospects, not clients; never store clinical data here.**
- `growth_calendar`: counsellor_id, date, topic_id, hook_family, status planned|scripted|recorded|posted|skipped.
- `growth_metrics`: counsellor_id, reel_id (nullable), week, views, likes, comments, keyword_comments, saves, shares, follows, dms, leads, consultations, entered_by (manual|screenshot), raw_screenshot_url (deleted after reading).
- `gmb_profiles`: counsellor_id, place_id, maps_url, website_url, last_audit_at.
- `gmb_audits`: counsellor_id, run_at, score, findings_json (schemas/gmb-audit.schema.json). Store **findings and the score**, not raw Places content (see Google caching rule in `rules/platform-rules.md`).
- `gmb_rating_log`: counsellor_id, date, rating, review_count, source = "counsellor_confirmed". (The app shows the live Places value and the counsellor taps "Save today's rating"; see P1-11.)
- `gmb_drafts`: counsellor_id, type review_reply|post|description|services|qna, input_text (cleaned), output_text, status, created_at.
- `growth_usage`: counsellor_id, month, scripts, handouts, renders, audits, ai_tokens, cost_estimate.

## 3. Server endpoints (suggested)

```
POST /growth/brand-kit                 save / update
GET  /growth/topics?specialty=&q=&today=1
POST /growth/scripts                   {topic_id, hook_family?, language, personal_line?} -> script + score
POST /growth/scripts/:id/regenerate    {part?: "hook"|"beats"|"caption"}
POST /growth/scripts/:id/approve
POST /growth/handouts                  {script_id} -> handout json + pdf_url + score
POST /growth/reels/:script_id/audio    upload audio -> captions
POST /growth/reels/:id/render          -> mp4 (async job)
GET  /growth/reels/:id                 status + url
GET  /c/:slug                          public lead page (web)
POST /c/:slug/lead                     lead capture (public, rate-limited, captcha)
GET  /growth/leads ; PATCH /growth/leads/:id
GET/POST /growth/calendar
POST /growth/metrics                   manual numbers or {screenshot} -> parsed numbers
POST /growth/profile-wizard            {screenshot} -> score + 3 bios
POST /gmb/connect                      {maps_url} -> place_id
POST /gmb/audit                        -> score + findings
POST /gmb/rating/confirm
POST /gmb/drafts                       {type, input} -> draft (ethics-checked)
GET  /gmb/report.pdf                   monthly report
```

All AI endpoints: run identifier cleaner on inputs → call Claude with the skill file as system prompt and JSON output → validate against schema → run Ethics Guard → (scripts/handouts) grade → return.

## 4. Flutter screens (app + web panel)

1. **Growth home**: streak, this week's plan, "Today's 5 topics", quick links (Studio, Leads, GMB Coach).
2. **Brand Kit** (first-run wizard, editable later).
3. **Profile Wizard**: upload Instagram profile screenshot → score card + 3 bios (copy buttons).
4. **Topic picker**: specialty tabs, search, filters (pillar, hook family, language), "Used" badge.
5. **Script view**: hook options (radio), beat table, on-screen text, caption, keyword, score chip; buttons: Regenerate part, Edit, Approve.
6. **Record**: teleprompter (speed slider, mirror, countdown), record / upload, retake.
7. **Captions editor** + **Preview** (9:16) + Render.
8. **Handout preview** (PDF viewer) + Share PDF.
9. **Share sheet**: Copy caption, Share video to…, Open in ChatGPT/Gemini/Canva, Download.
10. **Lead Page editor** + public page preview.
11. **Leads** list + status + WhatsApp button.
12. **Calendar** (month grid) + reminders settings.
13. **Results**: weekly entry form or screenshot upload; chart; "next hook" advice.
14. **GMB Coach**: connect link → score ring, findings by section (Checked automatically / You confirm / Not checked), rating tracker chart, Enhancer (description, services, categories), Reviews helper, Weekly post, Monthly report.

## 5. Background jobs

- Video render queue (existing FFmpeg plan).
- Handout PDF render (call the renderer service; see `reference/handout-renderer/`).
- Daily: build "Today's 5 topics" per counsellor (rotation rules in `phase-1/P1-03`).
- Reminders: calendar day-before and morning-of (push/email); weekly results nudge; monthly GMB report.
- Cleanup: delete raw screenshots after parsing; delete rendered videos N days after export (admin setting, default 14).

## 6. AI calls

- Model: the Claude model already used in the repo (latest Sonnet-class for generation, Haiku-class acceptable for grading/parsing if cost matters).
- Always JSON output validated against `schemas/`. On validation failure: one repair retry, then error to user.
- Temperature: generation 0.8, grading 0.
- Cache the system prompts (prompt caching) since the skill files are large and identical across calls.
- Log token usage to `growth_usage`.

## 7. Costs (rough, per counsellor action)

| Action | Cost driver |
|---|---|
| Script (generate + grade, up to 3 tries) | Claude tokens, a few cents at most |
| Handout (generate + grade + render) | Claude tokens + small Cloud Run time |
| Captions | Speech-to-text per minute |
| Video render | FFmpeg on Cloud Run, seconds of CPU |
| GMB audit | Google Places API Place Details (reviews/rating fields are billed at a higher SKU tier; check current pricing and the monthly free usage) + one website fetch |

Enforce monthly limits per plan in Admin (P1-14).

## 8. Privacy

- Add to `app/privacy_policy.md`: voice recordings, screenshots (deleted after reading), lead data collected on lead pages (controller = counsellor, processor = YourCounselor), Google Places data use, AI processing.
- Lead page shows a consent checkbox and a link to the counsellor's privacy note.
- India DPDP Act 2023: consent, purpose limitation, deletion on request (leads can be deleted by counsellor; lead can request deletion via link in every WhatsApp/email).
