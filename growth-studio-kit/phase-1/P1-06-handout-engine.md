# P1-06 Handout Engine (free guide PDF)

## Goal
Every script ships with its free handout: the "4th point" turned into a branded, 2-3 page A4 PDF that a viewer gets by commenting the keyword or from the lead page. This is what makes people comment, and what turns viewers into leads.

## Background files
- `skills/handout-engine.md` → `schemas/handout.schema.json`
- `skills/handout-grader.md` → `schemas/score.schema.json`
- Renderer: `reference/handout-renderer/` (Python + reportlab, JSON in → PDF out). Deploy as a small Cloud Run service `yc-handout-renderer` (or port it; the layout spec is in its README).

## Fixed structure (locked; same for every counsellor, only brand and content change)
1. Brand header: counsellor photo/logo + name + qualification; "FREE GUIDE / You commented "KEYWORD"".
2. Title band (brand colour) with one-line promise.
3. Optional "Why this matters": one sourced fact (source named).
4. The 4 points from the Reel as numbered cards (Why / How / Example); card 4 accent colour, "★ MOST IMPORTANT".
5. Core tool (table / checklist / prompt / text, per topic tool_type) with writing space.
6. Worked example (fictional, labelled).
7. 7-day action plan (Day, Do this, Time, ☐).
8. Questions people ask (3).
9. 5-minute quick win.
10. 3 common mistakes.
11. Next-step panel: counsellor's offer + 3 QR codes (WhatsApp with prefilled "Hi, I got the KEYWORD guide…", booking link, lead page or Instagram) + clickable links; kept together on one page.
12. Footer each page: name • WhatsApp • page number.
13. Disclaimer (mandatory, small grey, below the panel) from `rules/ethics-guard.md`.
Small "Made with YourCounselor" line in the footer (admin toggle; default on for free plans).

## Flow
`POST /growth/handouts {script_id}` → generate JSON → Ethics Guard → grade loop → render PDF → upload → return `pdf_url` + score. Re-render on brand kit change only when the counsellor taps "Update design".

## QA built into the renderer
- Fails if the PDF is not 2-3 pages; returns `layout_warnings` (e.g. panel orphaned) which trigger a compact retry (shorter FAQ answers).
- QR codes decoded after render (zbar/OpenCV) and compared with intended URLs.

## Acceptance checks
- [ ] The 4 point titles in the PDF exactly match the script's 4 points.
- [ ] 2-3 pages, panel never alone on a page, footer never overlaps.
- [ ] All 3 QR codes decode to the right URLs and number.
- [ ] Disclaimer present on the last page.
- [ ] Render < 5 s per PDF.

## Claude Code prompt
```
Implement P1-06 from growth-studio-kit/phase-1/P1-06-handout-engine.md. Deploy
growth-studio-kit/reference/handout-renderer as a Cloud Run service (Dockerfile included) and call it
from the server. Use skills/handout-engine.md, skills/handout-grader.md and schemas/handout.schema.json.
Add the Flutter PDF preview + share. Add a test that renders reference/handout-renderer/examples/*.json
and checks page count and QR decoding.
```
