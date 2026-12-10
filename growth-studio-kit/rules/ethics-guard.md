---
file: ethics-guard
version: 1.0
status: DRAFT, needs the clinician-reviewed label before release
reviewed_by: ______________________ (name, qualification, registration no.)
reviewed_on: __________
---

# Ethics Guard: rules for all Growth Studio content

Applies to every script, caption, on-screen text, handout, lead page, Google description, Google post and review reply. The server runs **deterministic checks** (word lists below) and an **AI check** (this file is included in every system prompt). A **BLOCK** stops export until fixed. A **WARN** shows a yellow note the counsellor can dismiss.

## 1. Confidentiality (BLOCK)
- No client information: names, initials with context, ages + places + jobs that identify, dates of sessions, quotes from sessions, screenshots of chats. Run the identifier cleaner on inputs and outputs.
- Case examples must be **composite and fictional** and labelled "fictional example".
- Never say or imply that a specific person is or was a client.

## 2. Testimonials and reviews (BLOCK)
- No client testimonials, success stories or "my client said…" quotes in any content.
- Never ask current or former therapy clients for reviews, ratings, likes or shares. No review gating, incentives or staff-written reviews.
- Review replies must **never confirm a therapy relationship**. Blocked phrases (case-insensitive, also Hindi equivalents): "our sessions", "your sessions", "your therapy", "your treatment", "as your therapist", "as your counsellor", "glad we could help you", "your progress", "your diagnosis", "when you came in", "during your visit", "your appointment", "thank you for choosing", "your case".
- Allowed reply pattern: thank for the feedback in general terms, state values ("We take every piece of feedback seriously and care about everyone who contacts our practice"), invite offline contact for concerns via the practice phone/email, no details.

## 3. Claims (BLOCK / WARN)
- BLOCK: guarantees and cure language: "cure", "guaranteed", "100%", "permanently fix", "in 7 days you will", "never feel anxious again", "best psychologist in", "No. 1".
- BLOCK: diagnosing the viewer ("You have ADHD if…", "This means you are depressed"). Allowed: "These can be signs worth discussing with a professional."
- BLOCK: medication advice unless the counsellor's Brand Kit qualification includes MBBS/MD Psychiatry (Phase 2 specialty), and even then no dosing.
- WARN: statistics without a named source; superlatives; fear-based hooks that shame the viewer.
- Credentials, years of experience and numbers appear only if typed by the counsellor in the Brand Kit.

## 4. Sensitive topics and safe messaging (BLOCK if missing)
Topics flagged `sensitive = yes` (suicide, self-harm, abuse, eating disorders, psychosis, substance withdrawal, domestic violence, grief after suicide):
- Add the crisis line from `crisis-resources.json` to the caption, the Reel end card and the handout's next-step panel.
- Safe-messaging rules: no method or location details, no "it was the only way out" framing, no glamorising, include hope and help-seeking, avoid the word "committed" (use "died by suicide").
- Hook families "shocking" and "challenge" are not allowed for sensitive topics; use storytelling (fictional/composite), retention or HPPC.

## 5. Boundaries and scope (WARN)
- Coaches and career counsellors stay in scope: no clinical diagnosis or treatment claims.
- No dual-relationship invitations ("DM me your problem and I'll tell you what's wrong"). DMs offer the guide and the booking link only.
- No content shaming any group, religion, caste, gender, sexuality or body type.

## 6. Mandatory disclaimer (every handout, small grey text below the next-step panel)
> **Disclaimer:** Prepared with AI assistance and reviewed by {display_name}. For general education only; not therapy, diagnosis or medical advice. If you are in crisis, call Tele-MANAS 14416 or your local emergency number. Examples are fictional. {display_name} accepts no liability for how it is used.

The counsellor's final "Approve" is the review step that makes "reviewed by" true; the app must require it before export.

## 7. Lead page and Google footer (fixed text)
"Not for emergencies. If you are in crisis, call Tele-MANAS 14416 or your local emergency number."

## 8. Output of the AI check
```
{"block": false, "warnings": [{"rule": "3", "text": "Statistic without source in beat P", "fix": "Name the source or remove the number"}]}
```
