# AI limits, alerts and support tickets

Decided by the owner on 27 December 2026. The code is `app/ai_gate.py` (the rules), `app/ai_gate_api.py` (the API,
System health and the AI status page), `app/support_api.py` (tickets and the Support portal) and migrations 038 and 039.

## Why

When an AI request or a video edit fails, the counsellor gets their credits back, but the AI provider (or our video
worker) has already been paid. If a bug made every request fail (as happened with Marathi scripts on 27 December
2026), or someone misused an account, the cost could grow without limit. These limits stop that and show the admin
why, with the button that fixes it.

Genuine counsellors never come near the limits. A test runs 1,000 counsellors working at once and nobody is stopped.
The AI key stays on the server; the app never holds it.

## What counsellors see

Every stop shows one message, never "come back tomorrow":

> "We're facing a technical issue on our servers. Our team is already working on it and it will be fixed soon. Your
> credits are back."

Only three messages differ: one request at a time ("Your last request is still being written…"), too many requests in
a few minutes ("Please wait a few minutes and try again."), and an account switched off for misuse ("…Write to
yourcounselor@fabeminds.com and we'll switch it back on.").

## The limits

All of them can be changed in the web admin: **AI status → Limits**.

| Limit | Default | What happens | Red card in System health | How it lifts |
|---|---|---|---|---|
| Failed AI requests for one counsellor in a day (scripts, guides and Consult together) | 2 | Their AI (scripts, guides, Consult) stops. A support ticket opens for them automatically (High), an alert shows and support is emailed. | "Name: AI (scripts, guides and Consult) stopped", with how long they've waited | Resolve their ticket in the Support portal, or press **Switch back on**. Either one lifts it at once and emails them "the issue is fixed". |
| Failed videos for one counsellor in a day | 2 | Their video edits stop (their writing still works). Automatic ticket, alert, email. | "Name: AI video edits stopped" | The same. |
| Stopped for more than 4 hours | 4 hours | The ticket turns **Urgent** and support gets a reminder email (once). | The card shows the waiting time | As above. |
| One AI request at a time per account | 1 for writing, 1 for Consult | A second request waits for the first. One left unfinished (server restart) frees its place after 3 minutes. | none | by itself |
| AI requests per account (scripts and guides) | 10 in 10 minutes | The request is refused. Consult isn't counted: a guided consultation is many quick answers, and Consult has its own daily limit. | none | after a few minutes |
| AI requests per network (many accounts on one connection) | 30 in 10 minutes | The same. | none | after a few minutes |
| Hitting those limits in one day | 3 times | That account's AI (and videos) are switched off. Alert and email. | "Name: All AI stopped" | **Switch back on** only |
| Pause for everyone: AI | 5 different counsellors failing, and 50% of all requests failing, within 15 minutes | Scripts, guides and Consult pause for everyone. Alert and email. | "AI (scripts, guides and Consult) paused for everyone" | **Resume now** (press Test now first). It does not restart by itself. |
| Pause for everyone: videos | 3 different counsellors' videos failing, and 50% failing, within 15 minutes | Video edits pause for everyone. | "AI video edits paused for everyone" | **Resume now** |
| Daily AI spending ceiling on our key | ₹2,000 (0 = none) | Scripts, guides and Consult pause for counsellors without their own key. Amber card at 80%. | "Daily AI spending ceiling reached" | **Allow for today**, or raise the ceiling. Resets at midnight (India time). |
| Daily video minutes for everyone | 300 minutes (0 = none) | New video edits wait. Amber card at 80%. | "Daily video minutes reached" | **Allow for today**, or raise the limit. Resets at midnight (India time). |
| Alert emails | 5 an hour | More alerts still show in the admin; the next email lists them in one summary. | none | |
| Blocked sign-up and booking requests (bots) | red at 100 a day, amber at 20 | Counted only; the per-network limits on sign-up and booking already refuse them. | "Many blocked sign-up or booking requests today" | nothing to do unless genuine people write to support |

Server limits, set by the deploy (shown read-only in AI status): at most **10 copies of the server**
(`deploy.yml --max-instances 10`) and at most **3 videos edited at the same time** (`REEL_MAX_WORKERS`; a new
worker doesn't start while 3 are busy, and a running worker takes the next video). Live load and the bill are in
Google Cloud: set **Billing → Budgets & alerts** on both projects.

Notes:
- Counsellors' credits are always given back when a request fails or is stopped.
- Requests refused for a normal reason (no credits, client details in the text) are not failures.
- Counsellors' own keys (BYOK) cost us nothing: their failures never stop anyone and the spending ceiling doesn't apply
  to them.
- Spend is an estimate from token counts (`app/growth/usage.py`): Growth Studio and Consult together.
- Video minutes and video failures are read from the video jobs themselves (`reel_jobs`).

## System health (top of every admin tab)

- Green **All working** when nothing needs you.
- A **red card** for everything stopped: what, why, since when (and how long), and the fix button: **Resume now**,
  **Allow for today**, **Change the ceiling**, **Switch back on**, **Open ticket**, **Switch on**.
- An **amber card** at 80% of the spending ceiling or the video minutes.
- **Earlier today** (grey): the day's alerts, each with Dismiss.

## AI status (the control panel)

- **Today**: the AI spend bar and the video minutes bar (amber at 80%, red at 100%), and blocked sign-ups and bookings.
- **AI scripts, Free guides, AI video edits, Consult**: state, today's numbers, **Test now** (one tiny real request,
  only when pressed), **Resume now** when paused, and **Switch off for everyone / Switch on**.
- **Stopped accounts**: who, what, how long they've waited, **Open ticket** and **Switch back on**.
- **Limits** and **Server limits**.

## AI has stopped: what do I check?

1. Open the web admin. Read the red card at the top: it says which limit stopped what, and has the fix button.
2. Open **AI status**. Press **Test now** on the feature.
   - "Not working: …": the AI service itself has a problem (key, balance, the provider is down). Check AI Model (the key)
     and the provider's status page. When Test now works again, press **Resume now**.
   - "Working": the AI is fine; the failures came from our side (for example saving the result). Look at the error code
     in the card or the ticket, and at the server logs. Fix, then **Resume now**.
3. Spending ceiling or video minutes reached: press **Allow for today** or raise the limit.
4. One counsellor stopped: open their automatic ticket (**Open ticket**), fix the cause, then **Resolve** it in the
   Support portal. They're switched back on and emailed at once.
5. Nothing in AI status explains it: check the feature switches and Growth Studio's own switch (Clinicians tab).

## The scheduler (optional)

`POST /v1/internal/ai-gate/sweep` with the `X-Cron-Token` header (the same token as the social scheduler) checks video
failures, sends reminders and held-back emails, and deletes AI counts older than 90 days. The admin pages and every
request do the same at most once a minute, so it is only needed when nobody is using the app. Suggested: every 15
minutes.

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
- Automatic tickets (from a counsellor being stopped) are marked Automatic and High priority, and turn Urgent after 4
  hours. Resolving one switches the counsellor back on and emails them "the issue is fixed".
- "Open ticket" in the web admin opens `/support?ticket=…` straight on that ticket.

## Where things are stored (migrations 038 and 039)

`ai_gate_settings` (limits and switches), `ai_attempts` (counts, times and short error codes only; the network is a
hash, never the address), `ai_inflight`, `ai_blocks`, `ai_pauses`, `admin_alerts`, `support_tickets`,
`support_ticket_events`, `support_staff`, `public_blocks` (blocked sign-ups and bookings per day, no addresses). AI
counts older than 90 days are deleted. Deleting an account deletes its tickets and AI counts.
