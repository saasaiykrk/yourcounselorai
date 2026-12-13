# Growth Studio: implementation plan for this repository

Written from the kit (00-START-HERE, 01-ARCHITECTURE, phase-1/*, skills/, rules/, schemas/, data/, reference/) and the
current code. No code has been written for it yet. Phase 2 (Meta and Google Business Profile APIs) is out of scope.

Each Phase 1 step is one branch and one pull request. Step files keep their acceptance checks; this plan says
**where** each step goes in this repository and **what has to change in the kit** to fit the repository's rules
(CLAUDE.md).

---

## 0. Conflicts with this repository, and the proposed fix

> **Owner's decision, 11 December 2026:** Growth Studio's marketing rules (Ethics Guard lists, prompts for scripts,
> captions and handouts) live in `app/growth/rules/` and are owner-approved; they do not wait for the
> `clinician-reviewed` label, because each counsellor approves every piece of their own content before export
> (CLAUDE.md, "Growth Studio"). This replaces rows 2 and 5 below. Rule 8 (crisis numbers from the register), the
> guard itself and the identifier cleaner still apply. Topic-bank clinical points (row 3) are decided in that step.
>
> **Topic banks, 13 December 2026:** the 1,200 topics ship in `app/growth/rules/topic-banks/`; each counsellor
> confirms a topic's 4 points before using it (a sensitive topic needs a second confirmation), an admin can hide any
> topic for everyone, and everything made from a topic passes the Ethics Guard. This replaces row 3.

These need the owner's (and for 1–5 the clinician's) agreement before step P1-02 starts.

| # | Kit says | Repository rule / fact | Proposed fix |
|---|---|---|---|
| 1 | Crisis lines from `rules/crisis-resources.json` (Tele-MANAS 14416 hard-coded in the disclaimer and footers; "Childline 1098") | CLAUDE.md rule 8: crisis numbers come **only** from `skill/clinical-assist/references/crisis-resources.md` (which names it **Child Helpline 1098**) | Delete the kit's JSON (the kit itself says to). Generate the short line, disclaimer and footer text from the existing register. A test fails if any growth text carries a number not in the register. |
| 2 | Skills, rules and topic banks copied to `skill/growth/` | Rule 4: clinical content lives only in `skill/`; `skill/**` needs the `clinician-reviewed` label and a CHANGELOG entry | Put them in `skill/growth-studio/` (SKILL-style folder with its own CHANGELOG). Every change to them goes through a `clinician-reviewed` pull request. |
| 3 | Topic rows reviewed and **edited in an admin queue** (stored in the database) | Rule 4 again: the 4 points of each topic are clinical content and must live in `skill/`, reviewed by pull request | The CSVs in `skill/growth-studio/topic-banks/` are the source of truth; the `status` column (draft/reviewed/retired) is changed **in git** under the label. The server imports reviewed rows read-only at start-up. The admin screen only **shows** the banks and can **hide** a row quickly (a kill switch), never edit its text. |
| 4 | Generation on "Sonnet-class", grading/parsing on "Haiku-class"; temperature 0.8 / 0 | Rule 3: only models listed in `app/ai_models.py`, chosen by the admin; adding one needs evals, the grading pack, a CHANGELOG entry and the label. `run_structured` uses structured JSON output with `effort`, not temperature | Use the admin's active model through `ModelRouter` for every call, with `run_structured` (JSON schema enforced by the API). A cheaper grading model is a later, separate `ai_models.py` change following rule 3. |
| 5 | Outputs reach the phone after the Ethics Guard | Rule 6: nothing reaches the phone without passing `inspect()`. `app/inspector.py` checks clinical consult replies, not marketing content | Treat the **Ethics Guard as the growth content inspector**: a new `app/growth/guard.py`, added to the `clinician-reviewed` file list in CI. Every growth output passes the identifier cleaner and the guard before it is returned. `app/inspector.py` itself is not changed. Owner and clinician to confirm this reading of rule 6. |
| 6 | Identifier cleaner on English, Hindi and Hinglish | `app/deid.py` has no Devanagari patterns: Hindi names and numbers written in Devanagari are not caught | Before Hindi ships: add Devanagari digits and Hindi name/number patterns to the cleaner, with new vectors in `fixtures/deid_vectors.json` (rule 2: failing vectors first, label required). Until then Hindi output is generated only from reviewed topic text and the counsellor's own typed lines, and the personal line is English/Roman only. |
| 7 | Lead page at `https://yourcounselor.in/c/<slug>` | `yourcounselor.in` is the marketing website; this server is `app.yourcounselor.in`. Top-level paths are booking links | `https://app.yourcounselor.in/c/<slug>`, reserving `c` (and `growth`) in `booking.RESERVED_SLUGS`. The slug defaults to the counsellor's booking link name. |
| 8 | Store photos, audio, video, PDFs in "existing storage" | There is no object storage: booking photos are `bytea` in Postgres | **New Google Cloud Storage bucket** (owner: create it, grant the Cloud Run service account access). Private objects, short-lived signed URLs, lifecycle rule deletes renders after N days. Small images (brand photo/logo) can stay in Postgres like booking photos. |
| 9 | FFmpeg render "on Google Cloud" | The API image is `python:3.11-slim` without FFmpeg; rendering is CPU-heavy | A separate **Cloud Run Job** `yc-reel-render` (own Dockerfile with FFmpeg and Noto Sans/Noto Sans Devanagari fonts), started by the API, writing to the bucket. Its own deploy workflow. |
| 10 | Handout renderer as its own Cloud Run service (reportlab) | reportlab cannot shape Devanagari, so Hindi handouts would render wrongly | English: port `reference/handout-renderer` into the API as a module (reportlab, < 5 s, no extra service). Hindi: an HTML→PDF path (WeasyPrint, which shapes Devanagari) in the render job. |
| 11 | Reminders by push and email | There is no push service; email goes through Resend (`app/notify.py`) | Email reminders first (Resend), using the booking reminder cron pattern (`/v1/internal/...` + `X-Cron-Token`). Push (Firebase Cloud Messaging) is a later step. |
| 12 | Speech-to-text | Not set up | Google Cloud Speech-to-Text v2 (`en-IN`, `hi-IN`, word timings). Owner: enable the API on the project. Transcribes the counsellor's real voice only; no voice is generated. |
| 13 | Screenshot reading (profile, insights) | Not set up; screenshots may show other people's names and photos | Sent to the active model as images, deleted right after reading, never stored; privacy policy and Play Data safety updated. |
| 14 | Places API key | New secret | `GOOGLE_MAPS_API_KEY` in Secret Manager only (`app/secrets.py`), restricted to Places API (New) and the server; budget alert. |
| 15 | Plans: Learn / Practice / Scale | `app/billing.py` has `learn`, `practice`, `byok_scale`, `scale` with feature tuples | Add a `growth` feature and monthly limits per tier in the admin pricing settings. **Owner decides:** does `byok_scale` use the counsellor's own Anthropic key for growth generations? |
| 16 | Camera and microphone | The Android app requests neither; the web panel CSP has no `media-src` | Add `CAMERA` and `RECORD_AUDIO` (asked only on the Record screen), update Play Data safety (audio, photos/videos, contact info for leads). Web panel: allow `getUserMedia` and `media-src 'self' blob:` in `app/web_panel.py`. |
| 17 | "InstaViralX / ViralX Virality OS" method | Third-party training material | Owner to confirm YourCounselor may use the method and its names commercially; skills/ are stated to be Fabeminds' own. |
| 18 | GMB audit rules L1–L39 from WorkPods (Apache-2.0) | — | Keep `LICENSES/` and the NOTICE in the repository next to `gmb-audit-rules.json`; never use the WorkPods name or logo. |

---

## 1. Where things go

```
skill/growth-studio/                 clinician-reviewed (label + CHANGELOG)
  SKILL.md, CHANGELOG.md
  skills/*.md                        background prompts (never sent to the app or a public URL)
  rules/ethics-guard.md, platform-rules.md, gmb-audit-rules.json
  data/specialties.json, hook-families.json, challenge-30-days.json
  topic-banks/*.csv                  source of truth for topics (status changed in git)
  schemas/*.schema.json
app/growth/                          new server package
  core.py        skill loader (versions), generate(), grade_and_improve(), usage log
  guard.py       Ethics Guard (deterministic + AI check); added to the clinician-reviewed list in CI
  brand.py, topics.py, scripts.py, handouts.py, reels.py, leads.py, calendar.py, results.py, gmb.py
  handout_pdf.py ported reference renderer (English); report template
  storage.py     GCS signed URLs
  api.py         /v1/growth/* endpoints, installed from app/main.py
  lead_page.py   public /c/<slug> page (server-rendered, like app/booking_web)
render-job/                          Cloud Run Job: FFmpeg reel render + WeasyPrint Hindi handouts
db/migrations/021_growth_*.sql ...   one migration per step that needs tables
mobile/lib/features/growth/          Flutter screens (app + /yc-app web panel)
growth-studio-kit/                   this kit, kept as the reference (not served, not deployed)
```

Endpoints follow the repository's style: `/v1/growth/...` (signed-in clinician, level from the verified row),
public pages without `/v1`, cron under `/v1/internal/growth/...` with `X-Cron-Token`.

---

## 2. Step by step

| Step | Server (this repo) | Database | App (mobile/lib/features/growth) | Owner / outside |
|---|---|---|---|---|
| **P1-01 Brand Kit** | `app/growth/brand.py`, `GET/PUT /v1/growth/brand-kit`, gate `409 BRAND_KIT_INCOMPLETE` on every growth route; E.164 via `normalize_mobile`; WCAG contrast check | `021_growth_brand_kit.sql`: `growth_brand_kits` (photo/logo as `bytea` like booking) | Growth tab entry, 4-page wizard (You, Look, Contact, Voice) with live preview, Settings › Brand Kit | — |
| **P1-12 Ethics Guard** (built second, used by all) | `app/growth/guard.py`: phrase lists EN/HI/Hinglish, length limits, regexes, crisis line from the register, disclaimer check, AI check; audit log | `growth_guard_log` (rule id, action, time; no content) | Red block banner / yellow warning chips widget | Clinician signs off `ethics-guard.md` |
| **P1-02 AI Core** | `app/growth/core.py` on `ModelRouter` + `run_structured`; cleaner on inputs and outputs; grade loop (≥ 9.0 average, none < 8, max 2 retries, keep best); prompt caching; usage | `growth_usage` | — | Clinician reviews `skill/growth-studio/` (label) |
| **P1-03 Topic banks** | Load reviewed CSV rows at start-up; `GET /v1/growth/topics` (search, filters); daily Today's 5 job | `growth_topic_usage` (who used which topic when), `growth_topic_hidden` (admin kill switch) | Topic picker with specialty tabs, search, filters, Sensitive label | Clinician marks rows `reviewed` in git |
| **P1-04 Script engine** | `POST /v1/growth/scripts`, regenerate (part), approve; keyword uniqueness; `evals/growth_scripts.py` (20 samples) | `growth_scripts` | Script view: 3 hooks, beat table (editable), chips, caption/pinned comment/DM text with copy, Approve | — |
| **P1-05 Reel studio** | Upload audio/video → Speech-to-Text → captions; `POST /v1/growth/reels/{id}/render` starts the Cloud Run Job; status endpoint | `growth_reels` | Teleprompter (speed, size, mirror, countdown), record video/audio or upload, caption editor, 9:16 preview | GCS bucket, Speech-to-Text API, render job deploy |
| **P1-06 Handouts** | `app/growth/handout_pdf.py` (ported renderer, QR check), generate + grade + render, signed URL | `growth_handouts` | PDF preview + share (download on web) | — |
| **P1-07 Share handoff** | Prompt builder from `open-in-ai-prompts.md` | — | Share screen: auto-copied caption, `share_plus` with Android Instagram intent fallback, downloads, WhatsApp link, Open in ChatGPT/Claude/Gemini/Canva, Mark as posted | — |
| **P1-08 Lead page + leads** | `GET /c/{slug}` (server-rendered, JSON-LD, strict CSP), `POST /c/{slug}/lead` (consent, honeypot, rate limit like `/v1/signup/start`), leads API, deletion link | `growth_leads` (consent text + time; never clinical data), purge job | Leads list with status, WhatsApp button, export, delete; "no clinical details" banner | Captcha choice (Cloudflare Turnstile or hCaptcha key in Secret Manager) |
| **P1-09 Calendar + streaks** | Plan-my-month generator, streak with monthly freeze, email reminders via cron | `growth_calendar` | Month grid, cadence picker, statuses | — |
| **P1-10 Profile wizard + results** | Screenshot read (deleted after), bios ≤ 150 chars (server-counted), results, next-hook advisor (refuses < 6 reels) | `growth_metrics` | Profile Wizard, Results entry/screenshot, chart, advice | — |
| **P1-11 GMB Coach** | Places API (New) client, listing search/connect, audit engine from `gmb-audit-rules.json`, rating tracker + next-rating maths, drafts via `gmb-writer.md` + guard, directory checklist, monthly report PDF | `gmb_profiles`, `gmb_audits` (findings only), `gmb_rating_log` (counsellor-confirmed), `gmb_drafts` | GMB Coach screens | Places API key + billing budget |
| **P1-13 Onboarding + challenge** | Challenge progress from `challenge-30-days.json`, nudges by email | `growth_challenge` | First-win flow, 30-day challenge, badges | Lessons in Learn library (content) |
| **P1-14 Admin + plans** | Feature switch per plan, monthly limits, kill switches (generation, Places, lead pages), costs dashboard, retention | `growth_settings` | — (web admin pages in `app/admin_web`) | Owner sets plan limits |

Order for the beta (kit's suggestion, adjusted): **P1-01 → P1-12 → P1-02 → P1-03 → P1-04 → P1-06 → P1-07 → P1-08 → P1-05**,
then P1-09, P1-10, P1-11, P1-13, P1-14 for public launch. P1-05 moves later because it needs the bucket, Speech-to-Text and
the render job; scripts, handouts, sharing and the lead page already work without it (counsellors can record in
Instagram's own camera with the teleprompter text).

---

## 3. What the owner needs to do before the steps that need it

1. Agree the fixes in section 0 (especially 1–6 with the clinician).
2. Clinician: review and sign `skill/growth-studio/` (ethics guard, skills, topic rows) under the label.
3. Google Cloud: create the storage bucket, enable Speech-to-Text, create a restricted Places API key and a budget alert.
4. Choose a captcha provider for the lead page.
5. Set plan limits (P1-14) and decide BYOK Scale's key use.
6. Confirm the right to use the InstaViralX method names.

## 4. Privacy and store

- Privacy policy: voice/video recordings, screenshots (deleted after reading), leads (counsellor is the controller,
  YourCounselor the processor), Places data, AI processing; DPDP consent and deletion.
- Play Data safety: audio, photos/videos, contact info (leads). Microphone and camera asked only on the Record screen.
- The repository's rule 5 applies to all of it: identifier values are never logged, only counts by type.
