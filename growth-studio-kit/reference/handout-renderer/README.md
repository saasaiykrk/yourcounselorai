# Handout renderer (reference implementation)

Turns `handout` JSON (schemas/handout.schema.json) + `brand` (schemas/brand-kit.schema.json) into the locked
2-3 page A4 free guide. Built and tested with the same layout used for YourCounselor's own handouts.

## Run locally
```
pip install -r requirements.txt
python3 renderer.py examples/handout-REL-PAUSE.json examples/brand-example.json out.pdf
```
`examples/handout-REL-PAUSE.pdf` is the output of that command (fictional counsellor).

## Deploy (Cloud Run)
```
gcloud run deploy yc-handout-renderer --source . --no-allow-unauthenticated \
  --set-env-vars INTERNAL_TOKEN=<secret>,ALLOWED_PHOTO_HOSTS=<your-storage-host>
```
Server calls `POST /render` with header `X-Internal-Token` and body `{"handout": {...}, "brand": {...}}`.
Response: PDF bytes, header `X-Pages`. If X-Pages is not 2 or 3, ask the handout engine for a shorter
or longer version (one retry), then accept.

## Locked layout (do not change per counsellor)
1 brand header (photo, name, qualification, registration, city; FREE GUIDE / You commented "KEYWORD")
2 title band (primary colour, accent underline) 3 optional why-now box 4 four numbered point cards, card 4 accent + "★ MOST IMPORTANT"
5 core tool (table / checklist / numbered / text / mono) 6 worked example (fictional) 7 7-day plan
8 three FAQs 9 quick win 10 three mistakes 11 next-step panel with up to 3 QR codes (WhatsApp prefilled,
booking, lead page) kept together with 12 the disclaimer; footer on every page (name, WhatsApp, page no.,
optional "Made with YourCounselor").

## After rendering (QA in the server)
- Decode QR codes (e.g. pyzbar/OpenCV) and compare with the intended URLs.
- Check the 4 point titles match the script.

## Hindi (Devanagari)
ReportLab does not shape Devanagari conjuncts correctly. For Hindi guides either:
(a) port this layout to an HTML template rendered by headless Chromium (recommended; same structure and
colours; Noto Sans Devanagari font), or (b) use ReportLab with HarfBuzz shaping if your version supports it.
English and Hinglish (Roman script) work with this renderer as is.

## Monthly GMB report (P1-11)
Add a second template `report` with: header, score ring (number + colour band), section table (pass/partial/
fail/to confirm counts), rating trend table, top 3 next actions, posts made, leads from lead page. Reuse the
helpers in renderer.py (band, xbox, table).
