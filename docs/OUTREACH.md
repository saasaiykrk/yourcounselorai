# Outreach: messaging new LinkedIn connections by hand

Web admin → **Outreach**. It turns the owner's own LinkedIn connections file into a to-do list: who to message, the
message ready to copy, and a record of who got what. People who reply or book reach the sales CRM.

**It never touches LinkedIn.** LinkedIn prohibits bots, scraping and automatic sending. This page opens a profile in a
new tab and copies text; the admin pastes it and presses Send. Keep it that way: no browser extension, no LinkedIn API
calls, no automatic sending.

It is separate from the mobile app, clinicians, clients, billing, bookings and the Social scheduler, and uses no AI.

## Using it
1. **Settings**: fill in your name. The demo link is already there. Copying is blocked until both are set.
2. **Get connections**: invite psychologists on LinkedIn, ask LinkedIn for your file once a week (larger archive,
   including connections; it can take up to 2 days), then upload the ZIP or `Connections.csv`. A preview shows the counts first.
3. **To message**: *Copy message & open profile* → check they are a psychologist → paste and send on LinkedIn →
   **Sent**. If they aren't, **Not a psychologist**.
4. **Follow up**: appears 10 days after the first message and 15 days after the first follow-up. After that, nothing more.
   **Replied**, **Booked** and **Not interested** stop the follow-ups.
5. **Everyone**: search, undo a wrong **Sent**, put someone back, or delete them.

## Rules in the code
- Since 20 December 2026 LinkedIn's file has no job titles, companies or emails, so everyone new is listed (names that
  say "Psychologist" come first). If a file does have job titles, clear matches go to *To message*, unclear ones to
  *Please check*, and the rest are not stored.
- Only people connected in the last 30 days are added (Settings). The same profile is never added twice, and uploading
  again never changes a status.
- At most 15 messages a day, first messages and follow-ups together, by India time. At the limit there is nothing to
  copy. A message that already went out can still be recorded after a confirmation, so nobody gets it twice.
- Stored: name, job title, company, profile link, connection date, status and times. Emails are dropped in the browser
  and refused by the server. Names and links are never logged; `admin_audit` gets counts only.

## Setting it up (owner's OK needed for each step)
1. Database: run `db/migrations/033_outreach.sql` in the Supabase SQL editor. New tables only; safe to run twice.
2. Merge and deploy. The tab stays hidden.
3. Switch it on:
   `gcloud run services update yourcounselor-api --region asia-south1 --update-env-vars OUTREACH_ENABLED=1`

**Switch it off:** the same command with `OUTREACH_ENABLED=0`. The tab disappears and the data stays.

## The sales CRM link (optional; the list works without it)
The CRM is a Google Sheet with an Apps Script web app, kept outside this repo. It needs script version 13 or later
(`outreachLead`, `outreachBooked`, `setupOutreach`), deployed as a new version of the same deployment.
1. In the script editor run `setupOutreach` once. The log shows the key. It opens only these two actions.
2. In Cloud Shell, where typing stays hidden:
```bash
read -rsp "Outreach CRM key: " v; echo; printf '%s' "$v" | gcloud secrets create outreach-crm-key --data-file=-
gcloud secrets add-iam-policy-binding outreach-crm-key --member=serviceAccount:$SA --role=roles/secretmanager.secretAccessor
gcloud run services update yourcounselor-api --region asia-south1 \
  --update-env-vars OUTREACH_CRM_URL=PASTE_THE_SCRIPT_WEB_APP_URL --update-secrets OUTREACH_CRM_KEY=outreach-crm-key:latest
```
3. Replace the code of the yourcounselor.in/freedemo page with the version that passes on the link's code (`?li=...`).

How it behaves:
- **Replied** → a lead for the CRM's owner (first person in its Team tab), source LinkedIn, follow-up today.
- **Booked through the person's link** → the booking joins their lead, or makes one for the owner. The tab marks them
  *Demo booked* the next time it is opened or refreshed.
- **Booked another way** → click **Booked**; adding the phone number joins the lead that has it. The number is passed
  on, not kept here.
- If the CRM doesn't answer, the lead waits and is sent the next time the tab is opened.

## Code
`app/outreach/` (`core.py` rules, `service.py` flow, `store.py` data, `crm.py` CRM link, `api.py` routes),
`app/admin_web/outreach.js` (all top-level names start with `outreach`: the admin scripts share one scope),
`tests/test_outreach.py` and `tests/outreach_file.mjs`.
Not yet checked against a real export from after 20 December 2026: confirm the columns with the first real file.
