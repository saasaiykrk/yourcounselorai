# P2-01 Instagram / Facebook posting (from the developer's Reel Studio plan, Phase 2)

Keep the original plan's decisions: each counsellor connects their own Instagram professional account
(Business or Creator) once; nothing posts without their final confirmation.

## Build
- Meta developer app with "Instagram API with Instagram Login"; scopes for content publishing.
- Connect screen (Account > Connect Instagram), token storage encrypted, refresh before expiry, disconnect.
- Publishing: create a REELS media container from the rendered MP4 URL (signed, short-lived) + caption, poll
  status, then publish. Read the account's publishing limit from the API before scheduling; never assume it.
- Scheduling via the server's existing scheduled jobs; retries with backoff; failure reasons shown.
- Facebook Page Reels (optional) via the Pages API.
- Data deletion callback + deauthorize callback; privacy policy update.
- AI-content label: use Meta's AI disclosure field if Meta requires it for AI-assisted scripts.
- Music: still royalty-free only (Instagram library not available via API).

## Acceptance
- [ ] Post-now and scheduled posts work on test accounts; failures show the API error in plain words.
- [ ] Revoking access in Instagram stops scheduled posts and shows "Reconnect".

## Claude Code prompt
```
Implement P2-01 from growth-studio-kit/phase-2/P2-01-meta-posting.md on top of the Phase 1 Reel Studio.
Use the official Instagram Platform Content Publishing endpoints current at build time (check Meta's docs),
encrypted token storage, publishing-limit checks, scheduling, retries, and the data-deletion callback.
```
