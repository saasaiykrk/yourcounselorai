# P2-02 Comment keyword → private reply (Meta)

## Rules to design around (verify in Meta docs at build time)
- One private reply per comment, within 7 days of the comment.
- Further messages only within the 24-hour window after the person replies.
- Needs comments + messaging permissions through App Review.

## Build
- Webhook for comments on the counsellor's Reels → match the Reel's keyword (case-insensitive, typo-tolerant:
  Levenshtein ≤ 1) → send one private reply: the script's `dm_reply` with the lead-page guide link.
- Opt-out words (STOP) respected; log every message; daily cap per account; pause switch.
- Never send clinical advice in DMs; the message offers the guide and the booking link only.

## Claude Code prompt
```
Implement P2-02 from growth-studio-kit/phase-2/P2-02-comment-to-dm.md: comment webhook, keyword matching,
one private reply per comment within Meta's limits, logging, opt-out and caps.
```
