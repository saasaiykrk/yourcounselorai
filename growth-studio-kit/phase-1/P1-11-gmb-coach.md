# P1-11 GMB Coach (Google Business Profile, no approvals)

## Goal
"Psychologist near me" searches are often a practice's biggest source of new clients. GMB Coach audits the counsellor's Google Business Profile, tracks their rating, writes the improvements, drafts review replies and weekly posts, and sends a monthly report, **without the Google Business Profile API** (that is Phase 2). The counsellor pastes the drafts into Google themselves.

Rules are adapted from two open-source audit tools (see `LICENSES/`): 39 local rules (WorkPods Local SEO, Apache-2.0) plus therapist-specific rules written for YourCounselor. Full list with data sources: `rules/gmb-audit-rules.json`.

## Data sources (Phase 1)
| Source | What | Approval |
|---|---|---|
| **Google Places API (New)**: Place Details, Text Search | name, address, phone, website, hours, business status, primary type, types, rating, review count, up to 5 reviews, photo count (max 10 refs), Maps URL, service-area flag | API key only (Google Cloud billing). No review. |
| Counsellor's **website / YC lead page** (server fetch) | NAP match, schema, click-to-call, hours, map embed | none |
| **Counsellor confirms** (checkboxes / paste) | claimed, secondary categories, description text, services, attributes, posts, replies to reviews | none |

Every finding is labelled **Checked automatically**, **You confirmed**, or **Not checked** (never reported as a failure when we could not look).

### Places API calls
- Find the listing: `POST https://places.googleapis.com/v1/places:searchText` with `textQuery = "<name> <city>"`, field mask `places.id,places.displayName,places.formattedAddress`. Show top 5 → counsellor picks "This is me". Store `place_id` only.
- Details: `GET https://places.googleapis.com/v1/places/{place_id}` with header `X-Goog-FieldMask: id,displayName,formattedAddress,nationalPhoneNumber,internationalPhoneNumber,websiteUri,regularOpeningHours,businessStatus,primaryType,primaryTypeDisplayName,types,rating,userRatingCount,reviews,photos,googleMapsUri,pureServiceAreaBusiness`.
- Competitors (live, not stored): `places:searchText` with `"<target search> in <city>"` (target search chosen by counsellor, e.g. "couples counsellor Pune"), `places.id,places.displayName,places.primaryType,places.types,places.rating,places.userRatingCount`, top 10.
- Use the server key restricted to Places API and to the server's IPs; never ship it in the app.
- **Billing**: rating/reviews fields bill at a higher SKU tier; check current Google Maps Platform pricing and free monthly usage, and cap audits per plan (P1-14).
- **Caching rule** (Google Maps Platform terms): store `place_id` freely; do **not** store raw Places content long term. Store only our derived findings/score. The rating history is **counsellor-confirmed** (below).

## Features
1. **Connect**: search by name + city, pick the listing; optional website URL.
2. **Audit** (score 0-100, weighted by severity: high 3, medium 2, low 1; pass 1, partial 0.5, fail 0, not-checked excluded). Sections: Profile basics, Categories, Description & services, Hours, Photos, Reviews, Posts, Website, Trust, Therapist essentials. Each finding: what we found, why Google cares, exactly what to do (with a "Write it for me" button where AI helps).
3. **Rating tracker**: live rating and count from Places; counsellor taps **"Save today's numbers"** (stored as counsellor-confirmed). Chart over time.
   - "Next rating" calculator: reviews of 5★ needed to reach target T from rating R with n reviews: `k = ceil(n × (T − R) / (5 − T))` (show as "about k", because Google rounds). Show for the next 0.1 step and for 4.8.
4. **Profile Enhancer** (AI, `skills/gmb-writer.md`):
   - Description ≤ 750 characters, no URLs, no offers or prices, names services + city + languages + online/in-person, qualification from Brand Kit only.
   - Services list (name + 1-2 line description each), with the area in the name where natural ("Couples Counselling in Pune").
   - Category suggestions from an allowed list (Psychologist, Counselor, Psychotherapist, Mental health service, Marriage or relationship counselor, Child psychologist, Family counselor, Career guidance service, Addiction treatment center…), primary + up to 9 secondary, matched to their specialties and to what top competitors use.
   - Attribute checklist (online appointments, languages, wheelchair access, appointment required…).
   - Photo plan: professional headshot, clinic exterior with signage, reception/therapy room (no people), team; never client photos.
5. **Reviews helper**: counsellor pastes a review (cleaner runs) → reply draft following `rules/ethics-guard.md` review-reply rules (never confirm the reviewer was a client, no details, calm, generic contact line for concerns). Low-star reviews: shows a "pause before replying" card and 2 tone options. **Copy & open Google** opens the listing (`googleMapsUri`) to paste.
6. **Weekly Google post**: built from the counsellor's latest approved script: ≤ 1,500 characters, no phone number in the text (Google rejects it), CTA button suggestion "Book" → booking link, image = Reel cover or handout cover. Copy & open.
7. **Directory consistency**: shows the exact name, address and phone to copy into Practo, Justdial, Lybrate, Sulekha, their website and lead page; counsellor ticks each as done (we do not scrape those sites).
8. **Monthly report PDF**: score trend, rating trend, done/next 3 actions, posts made, leads from lead page. Rendered by the handout renderer (second template, `report` mode; spec in `reference/handout-renderer/README.md`).

## Ethics (mandatory)
- No feature asks therapy clients for reviews or testimonials. The "review link" (`https://search.google.com/local/writereview?placeid=<id>`) is offered only for **non-client audiences** (workshop/training attendees, organisations, peers), with the warning: "Do not send this to current or past therapy clients."
- No review gating, no incentives, no fake or staff reviews (also against Google policy).

## Acceptance checks
- [ ] A counsellor with a Maps listing gets an audit in < 10 s; sections the API cannot see are "You confirm" or "Not checked", never "fail".
- [ ] Raw Places content is not persisted (only place_id, findings, counsellor-confirmed numbers).
- [ ] Description draft ≤ 750 characters with no URL; post draft ≤ 1,500 characters with no phone number.
- [ ] Review reply drafts never contain words implying a therapy relationship (test list in `rules/ethics-guard.md`).
- [ ] "Next rating" maths unit-tested (e.g. R 4.5, n 20, T 4.6 → 5).

## Claude Code prompt
```
Implement P1-11 from growth-studio-kit/phase-1/P1-11-gmb-coach.md. Add a server-side Google Places API (New)
client (key from secret manager, restricted), the listing search + connect flow, the audit engine driven by
rules/gmb-audit-rules.json (weights, statuses, data sources), counsellor-confirm inputs, the rating tracker
with counsellor-confirmed snapshots and next-rating maths, the enhancer/review/post drafts via
skills/gmb-writer.md with ethics checks, the directory checklist and the monthly report. Do not store raw
Places content. No Google Business Profile API calls (Phase 2).
```
