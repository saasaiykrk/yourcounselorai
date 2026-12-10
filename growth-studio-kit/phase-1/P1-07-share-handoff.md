# P1-07 Share Handoff (one tap, no API)

## Goal
Get the finished Reel and caption into Instagram, Facebook, YouTube Shorts or WhatsApp Status, and the prompt into ChatGPT/Gemini/Claude/Canva, **without any platform integration**.

## Share screen
1. **Copy caption** (auto-copied when the share screen opens; toast "Caption copied, paste it in Instagram").
2. **Share video to…**: OS share sheet with the MP4 (Flutter `share_plus` or equivalent). On Android you may target Instagram directly with an `ACTION_SEND` intent to package `com.instagram.android` (video/mp4); fall back to the generic sheet. On iOS use the share sheet.
   - Note: no platform lets apps prefill a Reel caption; that is why it is copied first.
3. **Download MP4** and **Download handout PDF**.
4. **WhatsApp Status / chat**: share sheet; for the handout, a prefilled `https://wa.me/?text=` message with the lead-page link.
5. **Open in AI tools** (for carousels, thumbnails, extra visuals):
   - Builds a ready prompt from the script (`skills/open-in-ai-prompts.md` templates: carousel, thumbnail, Story sequence, LinkedIn post).
   - ChatGPT: `https://chatgpt.com/?q=<url-encoded prompt>` (prefill supported at time of writing; verify).
   - Claude: `https://claude.ai/new?q=<url-encoded prompt>` (verify).
   - Gemini / Canva / others: copy prompt to clipboard, then open `https://gemini.google.com/app` or the Canva app.
   - Keep prompts under 2,000 characters for URL prefill; otherwise clipboard.
6. **Mark as posted**: counsellor taps where they posted (self-reported) → calendar + streak update.

## Recommended free editors (shown as tips, not integrations)
Instagram's **Edits** app, **Canva** (free plan), **InShot**. Do **not** recommend CapCut in India (banned).

## Acceptance checks
- [ ] On Android, "Share to Instagram" opens Instagram's composer with the video.
- [ ] Caption is in the clipboard when the share screen opens.
- [ ] Each "Open in" button works or falls back to copy + open.
- [ ] No Meta SDK or Graph API code added.

## Claude Code prompt
```
Implement P1-07 from growth-studio-kit/phase-1/P1-07-share-handoff.md in the Flutter app and web panel:
share screen with auto-copied caption, OS share of the MP4 (Android Instagram intent with fallback),
downloads, WhatsApp share, Open-in-AI buttons using skills/open-in-ai-prompts.md, and "Mark as posted".
```
