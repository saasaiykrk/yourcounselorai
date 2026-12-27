# AI limits, alerts and support tickets

Decided by the owner on 27 December 2026. The code is `app/ai_gate.py` (the rules), `app/ai_gate_api.py` (the API
and the admin's AI status page), `app/support_api.py` (tickets and the Support portal) and migration 038.

## Why

When an AI request fails, the counsellor gets their credits back, but the AI provider has already been paid for the
tokens. If a bug made every request fail (as happened with Marathi scripts on 27 December 2026), or someone misused an
account, the cost could grow without limit. These limits stop that and tell the admin why.

Genuine counsellors never come near the limits. A test runs 1,000 counsellors working at once and nobody is stopped.
The AI key stays on the server; the app never holds it.

## The limits

All of them can be changed in the web admin: **AI status → Limits**.

| Limit | Default | What happens | What the counsellor sees |
|---|---|---|---|
| Failed AI requests for one counsellor in a day (scripts and guides together) | 2 | Their AI writing stops until midnight (India time). A support ticket opens for them automatically, an alert shows in the admin and an email goes to support. | "Something went wrong on our side. We've reported this issue to our team and your credits are back. Please try again tomorrow." |
| One AI request at a time per account | 1 | A second request waits for the first to finish. A request left unfinished (for example after a server restart) frees its place after 3 minutes. | "Your last request is still being written. Please wait for it to finish." |
| AI requests per account | 10 in 10 minutes | The request is refused. | "That's a lot of requests in a few minutes. Please wait a few minutes and try again." |
| AI requests per network (many accounts on one connection) | 30 in 10 minutes | The same. | The same. |
| Hitting those limits in one day | 3 times | That account's AI is switched off until an admin switches it back on. Alert and email. | "AI on your account has been paused after a very large number of requests. Write to yourcounselor@fabeminds.com and we'll switch it back on." |
| Pause for everyone | at least 5 different counsellors failing, and at least 50% of all requests failing, within 15 minutes | AI writing (scripts and guides) pauses for everyone for 15 minutes, then restarts by itself. Alert and email. | "AI writing is paused for a short while. Please try again after 2:45 PM (India time)." |
| Daily spending ceiling on our AI key | ₹2,000 (0 = no ceiling) | AI writing pauses until midnight (India time). Alert and email. | "AI writing is paused for today. Please try again tomorrow." |

Notes:
- Counsellors' credits are always given back when a request fails or is stopped.
- Requests refused for a normal reason (no credits, client details in the text) are not failures.
- Counsellors' own keys (BYOK) cost us nothing: their failures never stop anyone and the spending ceiling doesn't apply
  to them.
- Spend is an estimate from token counts (`app/growth/usage.py`), the same figure as Growth Studio → usage.

## Switches (AI status)

- **AI scripts, Free guides, AI video edits, Consult**: each can be switched off for everyone and back on. Counsellors
  see "… is switched off for a short while. Please try again later."
- **Test now**: sends one tiny real request to the AI service and shows "Working" or the exact error. It runs only
  when pressed (a fraction of a rupee). Video edits run on the video worker, so their card points to Growth → Activity.
- **Resume now**: lifts a pause for everyone (failures or spending) at once.
- **Switch back on**: for a stopped account. Its earlier failures are cleared, so it starts fresh.

## Alerts

Red alerts sit at the top of every admin tab until dismissed. Each one says what stopped, why, since when and when it
restarts, for example:
- "AI writing paused for everyone: 12 of 15 AI requests failed in 15 minutes, from 6 counsellors … restarts at 2:45 PM"
- "Daily AI spending ceiling reached: … paused until midnight"
- "A counsellor's AI stopped for today: 2 AI scripts requests failed …"

Every alert is also emailed to yourcounselor@fabeminds.com.

## AI has stopped: what do I check?

1. Open the web admin. Read the red alert at the top: it says which limit stopped what.
2. Open **AI status**. Press **Test now** on the feature.
   - "Not working: …": the AI service itself has a problem (key, balance, the provider is down). Check AI Model (the key)
     and the provider's status page. Writing pauses for everyone come back by themselves after 15 minutes.
   - "Working": the AI is fine; the failures came from our side (for example saving the result). Look at the error code
     in the alert or the ticket, and at the server logs.
3. Spending ceiling reached: raise it in Limits, or wait until midnight, or press Resume now.
4. One counsellor stopped: open their automatic ticket in the Support portal, fix the cause, then press
   **Switch back on** in AI status → Stopped accounts.
5. Nothing in AI status explains it: check the feature switches and Growth Studio's own switch (Clinicians tab).

## Support tickets and the Support portal

- In the app, every Growth Studio error has **Report this problem**, and Account has **Report a problem or ask for
  help**. The app sends the screen, the error, the app version, the phone's system and an optional note. The server
  adds the counsellor's own name, email and mobile from their account.
- Never case text, Consult text or client details. A note with names, phone numbers or IDs is refused (CLAUDE.md
  rule 5). The existing Consult "Report a reply" stays as it is.
- Each ticket is emailed to yourcounselor@fabeminds.com. At most 10 reports per person a day.
- The **Support portal** is its own page at `/support` (a link sits at the bottom of the admin menu):
  - filters: Pending (open and in progress), Open, In progress, Resolved, All; search; priority; Assigned to me;
  - on each ticket: Resolve, Reopen, Mark in progress, Assign to me, priority, internal notes, the full history, and
    the same person's other tickets;
  - one-tap Email, Call and WhatsApp with the counsellor's own details;
  - **Team** (admins only): add support staff by email (they need a YourCounselor account first). Staff can sign in
    to `/support` only, never to the admin.
- Automatic tickets (from a counsellor being stopped) are marked Automatic and High priority.

## Where things are stored (migration 038)

`ai_gate_settings` (limits and switches), `ai_attempts` (counts, times and short error codes only; the network is a
hash, never the address), `ai_inflight`, `ai_blocks`, `ai_pauses`, `admin_alerts`, `support_tickets`,
`support_ticket_events`, `support_staff`. Deleting an account deletes its tickets and AI counts.
