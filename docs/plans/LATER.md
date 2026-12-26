# Ideas kept for later (owner's decisions)

## Regional languages: built 25 December 2026
Scripts, teleprompter and captions in 16 languages (`app/growth/languages.py`). Still later: free guides and
keywords-only captions in the new languages, and the crisis line wording (`docs/plans/helpline-translations.md`,
waiting for the owner).

## "Make Hindi version" of a script (discussed 25 December 2026, not built)
A button on a finished English script that rewrites it in Hindi or Hinglish: same topic, 4 points and comment
keyword, in spoken words (not a literal translation), through the same checks. The counsellor records it in their own
voice (no AI voice or lip-sync). Credit cost to be decided by the owner.

## Hindi font inside the app (suggested 25 December 2026, awaiting the owner)
Bundle Noto Sans Devanagari in the phone app so Hindi looks the same on every phone (about 0.2 MB).

## Instagram comments and DMs, automatic (owner, 26 December 2026; after Meta approval)
Once Meta approves the app (App Review, business verification, privacy and data-deletion pages):
- The counsellor connects their own Instagram professional account (Login with Instagram; we never see the password).
- **Keyword auto-reply:** someone comments the reel's keyword (e.g. CALM) → a private DM goes out with the
  counsellor's own reply, e.g. "Thank you for replying. Please find the guide here." The counsellor sets the reply
  per reel and can attach links: the free guide, their appointment/booking link, website, or any other link.
- **Automatic replies to any DM** (welcome / away message), written and approved by the counsellor.
- **Inbox** in YourCounselor: read and reply to DMs from the platform.
- Built on the script's post texts (keyword + keyword reply + links): they become the automation rule.
- Safety: auto-replies send only words the counsellor approved (the AI never chats with the public); a DM that
  mentions self-harm gets no auto-reply but the register's crisis line, and the counsellor is alerted; no advice by
  DM, only an invitation to book; store as little DM text as possible, delete on disconnect, never send it to
  analytics. Meta's limits apply (one private reply per comment, replies within 24 hours of their last message).
- The guide goes as a link to a hosted guide page (see below), which also works in DMs.

## Hosted guide page (suggested 26 December 2026, not built)
Each free guide gets its own web link (e.g. app.yourcounselor.in/g/…): opens the guide on any phone, with a download
button and the counsellor's booking box. Sent in DMs, bio, WhatsApp. Needed for the Instagram auto-DM.

## Move captions after editing (discussed 26 December 2026, on hold for cost)
Built now: "Caption position" (Auto / Top / Middle / Bottom) chosen before editing. On hold: moving captions on a
finished reel. Captions are burned into the video, so it means drawing the reel again from the saved edit (no AI, no
tokens, but some server time). The owner will decide later, weighing the cost; if built, allow only a few redraws
per video.
