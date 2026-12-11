---
file: platform-rules
version: 1.0
note: Platform limits change. Re-verify each line before release and every 6 months.
---

# Platform rules the generators and UI must respect

## Instagram / Facebook Reels (Phase 1: counsellor posts manually)
- 9:16, 1080x1920, up to 90 s for the Studio (Instagram allows longer; short performs better for this method: 30-50 s).
- Caption up to 2,200 characters; keep the keyword in the first line; 3-5 hashtags.
- Keep the top ~220 px and bottom ~420 px free of text (UI overlays).
- Apps cannot prefill the caption through the share sheet; copy it to the clipboard first.
- Instagram may show less reach for content that looks like a duplicate of other accounts' content; every script must carry personal variation (personal line, different hook) and the counsellor's own voice.
- AI disclosure: if Meta's tools ask whether content was made with AI, the counsellor decides; their own voice and face are real, the script is AI-assisted. Show a tip, not a rule.
- Music: Instagram's library cannot be added by apps; only royalty-free/licensed music in the render.

## Google Business Profile (Phase 1: counsellor pastes)
- Description: up to 750 characters; no URLs, no HTML, no promotional offers or prices, no phone numbers.
- Post: up to 1,500 characters; do not include phone numbers in the text (posts with phone numbers can be rejected); one CTA button (Book / Call / Learn more).
- Business name must be the real-world name; no keyword stuffing ("Dr X Best Psychologist Pune" can lead to suspension).
- Reviews: no incentives, no gating, no reviews by staff or on behalf of others.

## Google Maps Platform (Places API)
- API key server-side only, restricted to Places API (New) and server IPs.
- Store `place_id` long term; do not store other Places content long term; show live values and store our own derived findings and counsellor-confirmed numbers.
- Attribution: when showing Places data (e.g. reviews), show the Google attribution as required by the Places API policies.

## WhatsApp
- Use `https://wa.me/<E.164 without +>?text=<url-encoded>` links only (click-to-chat). No WhatsApp Business API in Phase 1.
