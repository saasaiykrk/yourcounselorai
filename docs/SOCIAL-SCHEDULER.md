# Social post scheduler (web admin → Social)

Schedule posts with images or videos to your own **LinkedIn profile**, **Facebook Page** and **Instagram**
(professional account linked to that Page), from the web admin at `https://app.yourcounselor.in/admin`.
Admins only. Clinicians never see it. It is **off until `SOCIAL_ENABLED=1`** is set, so merging changes nothing.

- Accounts and posts belong to the admin panel, not to one admin. Every admin login (for example two of your
  own emails, both marked admin) sees the same connected accounts and the same schedule. Signing out changes nothing.
- Cloud Scheduler calls the server every 15 minutes and publishes whatever is due. Nobody needs to be signed in.
- Cost: runs on the existing Cloud Run service. Cloud Scheduler gives 3 jobs free per billing account (booking
  reminders use one). Media storage is a few rupees a month.

Code: `app/social/` (providers, service, store, storage, api), `app/admin_web/social.js`,
`db/migrations/030_social_scheduler.sql`, tests in `tests/test_social.py`.

## One-time setup

All commands run in **Cloud Shell** (project `yourcounselor-beta`). Paste one block at a time.

### 1. Database
Run `db/migrations/030_social_scheduler.sql` in the Supabase SQL editor (safe to run again).

### 2. Private bucket for images and videos
```bash
gcloud config set project yourcounselor-beta
SA=504294667459-compute@developer.gserviceaccount.com
gcloud storage buckets create gs://yourcounselor-social --location=asia-south1 --uniform-bucket-level-access --public-access-prevention
echo '[{"origin":["https://app.yourcounselor.in"],"method":["PUT","GET"],"responseHeader":["Content-Type"],"maxAgeSeconds":3600}]' > cors.json
gcloud storage buckets update gs://yourcounselor-social --cors-file=cors.json
gcloud storage buckets add-iam-policy-binding gs://yourcounselor-social --member=serviceAccount:$SA --role=roles/storage.objectAdmin
# Already done if you set up AI Reel Studio (lets the server sign upload links without a key file):
gcloud iam service-accounts add-iam-policy-binding $SA --member=serviceAccount:$SA --role=roles/iam.serviceAccountTokenCreator
```

### 3. LinkedIn app (free)
1. Go to <https://www.linkedin.com/developers/apps> → **Create app**. LinkedIn asks for a Company Page to link
   the app to (a YourCounselor page is fine; posts still go to your personal profile). Upload a logo, tick the terms.
2. **Products** tab → request **Share on LinkedIn** and **Sign In with LinkedIn using OpenID Connect**
   (both are approved instantly).
3. **Auth** tab → *Authorized redirect URLs* → add exactly:
   `https://app.yourcounselor.in/social/callback/linkedin`
4. Copy the **Client ID** and **Client Secret** (Auth tab) for step 5.

LinkedIn gives most apps a 60-day sign-in and no automatic renewal. The Social page counts the days down and
warns 10 days before. Click **Connect LinkedIn** again to renew. Scheduled posts are kept.

### 4. Meta app for Facebook + Instagram (free, one app for both)
Before you start: your Instagram must be a **Professional** (Business or Creator) account, linked to your
Facebook Page (Instagram app → Settings → Account type and tools; then Page settings → Linked accounts).

1. Go to <https://developers.facebook.com/apps/creation/> → pick your business portfolio → **Other** → **Business** → create.
2. Add the product **Facebook Login for Business** → Settings → *Valid OAuth Redirect URIs*:
   `https://app.yourcounselor.in/social/callback/meta`
3. **App settings → Basic**: Privacy Policy URL `https://app.yourcounselor.in/privacy`, app icon, category. Copy
   **App ID** and **App Secret** for step 5.
4. **App Review → Permissions**: the scheduler asks for `pages_show_list`, `pages_read_engagement`,
   `pages_manage_posts`, `business_management`, `instagram_basic`, `instagram_content_publish`.
   While the app is in *Development* mode these work for you as the app's admin.
5. Switch the app to **Live** (top of the dashboard) once it works. In Development mode, posts with images can
   be hidden from everyone except the app's admins. Meta may ask for business verification first.

### 5. Server settings (Cloud Run keeps these across deploys)
```bash
read -rsp "LinkedIn client secret: " v; echo; printf '%s' "$v" | gcloud secrets create linkedin-client-secret --data-file=-
read -rsp "Meta app secret: " v; echo; printf '%s' "$v" | gcloud secrets create meta-app-secret --data-file=-
gcloud secrets add-iam-policy-binding linkedin-client-secret --member=serviceAccount:$SA --role=roles/secretmanager.secretAccessor
gcloud secrets add-iam-policy-binding meta-app-secret --member=serviceAccount:$SA --role=roles/secretmanager.secretAccessor
gcloud run services update yourcounselor-api --region asia-south1 \
  --update-env-vars SOCIAL_ENABLED=1,SOCIAL_BUCKET=yourcounselor-social,SOCIAL_BASE_URL=https://app.yourcounselor.in,LINKEDIN_CLIENT_ID=PASTE_ID,META_APP_ID=PASTE_ID \
  --update-secrets LINKEDIN_CLIENT_SECRET=linkedin-client-secret:latest,META_APP_SECRET=meta-app-secret:latest
```
`BYOK_ENCRYPTION_KEY` (already set for AI keys) encrypts the social sign-ins too. `CRON_TOKEN` (already set
for booking reminders) protects the publish call. Optional: `SOCIAL_TIMEZONE` (default `Asia/Kolkata`),
`LINKEDIN_API_VERSION` (default `202610`), `META_GRAPH_VERSION` (default `v26.0`).

To switch the whole feature off again: `--update-env-vars SOCIAL_ENABLED=0`.

### 6. The publishing job (every 15 minutes)
```bash
gcloud scheduler jobs create http social-publish --location asia-south1 \
  --schedule "*/15 * * * *" --http-method POST \
  --uri "https://app.yourcounselor.in/v1/internal/social/publish" \
  --headers "X-Cron-Token=$(gcloud secrets versions access latest --secret cron-token)"
```

## Using it
1. Web admin → **Social** → **Connect LinkedIn** / **Connect Facebook + Instagram**. Approve, and you're sent back.
2. **New post**: text, pick accounts, add images (JPEG/PNG, up to 10 for Facebook and Instagram, 20 for LinkedIn)
   or one video (MP4/MOV, up to 500 MB), pick date and time (IST) → **Schedule**. **Post now** goes out
   within 15 minutes. **Save as draft** keeps it without posting.
3. **Bulk import**: a CSV with a `text` column (optional `hashtags`, `date` and `time` columns), a JSON list of
   `{text, hashtags, date, time}`, or text files with posts separated by a line of `---`. The screen has
   **Download sample CSV** and **Download sample JSON** buttons. Hashtags (with or without `#`, separated by spaces
   or commas, or a JSON list) are added on a new line at the end of the post. Dates may be `2027-01-05` or, as Excel
   saves them, `05/01/2027` (day first); times `18:30` or `6:30 PM`. Posts with their own date and time keep them;
   the rest fill the start date, times each day (for example `09:30, 18:30`) and days you choose →
   **Preview the schedule** → **Schedule all**. 500 posts at 2 a day fill 250 days.
4. **Calendar**: a month grid (or list). Click a post to edit, duplicate, cancel, delete, or **Try again** if it
   failed. Links open the published post.

Instagram needs an image or video in every post. A post can't mix images and a video.

## How it behaves
- Each post keeps a result per account. An account already posted to is never posted to again, so a run that
  stops half-way, or two runs at once, can't double-post.
- Network trouble or a rate limit is retried on the next 2 runs, then shown as failed with the network's message.
- An expired or disconnected account fails with "Reconnect…". Reconnect, then **Retry**.
- Instagram videos can take minutes to process. The post waits and publishes on a later run.

## Handover notes (for whoever continues this)
- Not yet run against the real LinkedIn / Meta APIs. The request shapes follow their current docs and are covered
  by `tests/test_social.py` with mocked HTTP. Verify end to end on first setup: connect, post text, an image and a video to each.
- LinkedIn company-page posting (needs the Community Management API approval) and first-comment / hashtags
  helpers are not built. `providers.py` is where to add them.
- Media in bulk import is not supported yet (text only; add media per post with Edit).
