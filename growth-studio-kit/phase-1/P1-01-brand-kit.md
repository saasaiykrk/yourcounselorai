# P1-01 Brand Kit

## Goal
Every Reel, caption, handout, lead page and Google draft uses the counsellor's own identity. Asked **once**, then locked and reused. Mirrors the InstaViralX "Brand Kit gate": nothing is generated until the kit has the required fields.

## User story
"As a counsellor, I fill in my details once in 3 minutes, and every piece of content after that looks and sounds like me."

## Fields (required ★)
| Field | Notes |
|---|---|
| ★ Display name | "Dr. Meera Shah" / "Meera Shah, Counselling Psychologist" |
| ★ Qualification | Free text the counsellor types. Never generated. |
| Registration no. | Optional (e.g. RCI CRR). Shown only if entered. |
| ★ Specialties | 1-3 from `data/specialties.json` |
| ★ Languages | English / Hindi / Hinglish (+ Marathi later) |
| ★ City | Used for local hooks and Google audit |
| ★ Photo | Square, used on handout header and lead page |
| Logo | Optional; if absent, use name wordmark |
| ★ Brand colours | Primary + accent. Offer 6 calm presets + custom hex. Auto-check contrast (WCAG AA for white text on primary). |
| ★ WhatsApp number | For handout CTA and lead delivery |
| Booking link | Default = their YC booking page (Practice plan) |
| Website | Optional |
| Instagram handle | Optional but recommended |
| Facebook / YouTube | Optional |
| Google Maps link | Optional here; required for GMB Coach |
| ★ Offer | Short CTA offer, e.g. "Free 15-minute discovery call". Validate: no guarantees, no discounts on therapy outcomes. |
| ★ Tone | Warm / Professional / Friendly-casual |
| Must say / Never say | Free lists (e.g. "Never say 'cure'") |

## Screens
- First-run wizard (4 pages: You, Look, Contact, Voice) with live preview of a handout header and lead page.
- Settings > Brand Kit (edit any time; changes apply to new content only).

## API
`GET/POST /growth/brand-kit`. Server validates required fields, phone format (E.164), URL formats, colour contrast.

## Logic
- `brandKitComplete(counsellor)` gate: all Growth endpoints return `409 BRAND_KIT_INCOMPLETE` with the missing fields until complete; the app routes to the wizard.
- Store photo/logo in existing storage; generate a 512px square and a 256px circle crop.

## Acceptance checks
- [ ] Cannot generate a script before required fields are filled.
- [ ] Contrast warning appears for light primary colours.
- [ ] Editing the kit does not change already-exported handouts.
- [ ] No field is ever auto-filled by AI (qualification, registration, offer are counsellor-typed only).

## Claude Code prompt
```
Implement step P1-01 from growth-studio-kit/phase-1/P1-01-brand-kit.md following growth-studio-kit/PLAN.md.
Add the growth_brand_kits table/collection, the GET/POST /growth/brand-kit endpoint with validation,
the brandKitComplete gate middleware for all /growth/* routes, and the Flutter first-run wizard and
settings screen for both the app and the /yc-app web panel. Write tests for validation and the gate.
```
