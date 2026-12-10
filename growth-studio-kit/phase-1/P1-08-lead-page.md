# P1-08 Lead Page + Leads (replaces Meta comment-to-DM in Phase 1)

## Goal
Turn viewers into enquiries without Instagram APIs. Every counsellor gets a public page for their bio link: `https://yourcounselor.in/c/<slug>`. It lists their free guides; visitors get a guide in exchange for name + WhatsApp (with consent), then see the counsellor's offer and booking link.

## The CTA becomes
"Comment PLAN and I'll send it, or grab it from the link in my bio." The counsellor replies to keyword comments manually using the DM text from the script (copy button). Both paths deliver the same PDF.

## Public page (web, SEO-friendly, fast)
- Header: photo, name, qualification, city, languages, short bio (from Brand Kit / Profile Wizard).
- "Free guides" grid: cover card per handout (title, keyword, 1-line promise). Newest first; pin up to 3.
- Guide click → form: first name, WhatsApp (or email), consent checkbox ("I agree that [Name] may contact me about this guide and their services. I can ask for deletion at any time."), captcha. Submit → instant download + optional WhatsApp delivery link (`wa.me/<counsellor>?text=Hi, I downloaded the KEYWORD guide`).
- Offer block + "Book a session" (YC booking page) + WhatsApp button.
- `LocalBusiness`/`Person` schema.org JSON-LD (name, city, languages, services, sameAs links), canonical URL, Open Graph image. This page also strengthens the counsellor's Google presence (P1-11).
- Footer: "Not for emergencies. If you are in crisis, call Tele-MANAS 14416 or your local emergency number." + privacy note + "Made with YourCounselor".

## Leads list (app)
- Columns: name, guide, date, status (new / contacted / booked / became client / closed), WhatsApp button (logs "contacted").
- Leads are prospects only. The app shows a banner: "Do not record clinical details here."
- Export CSV; delete lead; lead can request deletion via the link in the delivery message.

## Abuse and privacy
- Rate-limit per IP, captcha, honeypot field; slug reserved-word list; counsellor can unpublish the page.
- DPDP Act: consent stored with text + timestamp; purpose shown; deletion honoured.

## Acceptance checks
- [ ] Page loads < 1.5 s on 4G, passes Google Rich Results test for the JSON-LD.
- [ ] Lead cannot be submitted without consent.
- [ ] Lead appears in the counsellor's list within 5 s; WhatsApp button opens the chat.
- [ ] Unpublished page returns 404.

## Claude Code prompt
```
Implement P1-08 from growth-studio-kit/phase-1/P1-08-lead-page.md: the public /c/:slug page (server-
rendered for SEO), lead capture endpoint with consent, captcha and rate limits, the leads list in the app,
and schema.org JSON-LD. Reuse the existing booking page link.
```
