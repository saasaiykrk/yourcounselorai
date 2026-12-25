# Outside services YourCounselor depends on

Owner's question, 25 December 2026: "what happens if tomorrow these stop their services?" This lists every outside
company or website the app relies on, what breaks if it is down, and what protects us. Checked against the code on
that date (search for the host names below to recheck).

## 1. While the app is running (what users would notice)

| Service | Used for | If it is down | What protects us / plan |
|---|---|---|---|
| **Google Cloud** (Cloud Run, Cloud Storage, Secret Manager) | Hosts the server, the video editor and uploaded videos; keeps the keys | The whole app is down | Google's uptime is very high. Everything runs from our own built images, so we could move to another host with the same Dockerfiles. |
| **Supabase** (Postgres database and sign-in) | All accounts, scripts, credits; signing in | App down, nobody can sign in | Standard Postgres: data can be exported and moved to any Postgres host. Keep regular backups (check the Supabase backup setting). |
| **Anthropic** (Claude) | The clinical assistant's replies | New clinical replies fail | An admin can switch to the other approved model (Gemini) in the admin panel (`app/ai_models.py`). |
| **Google Gemini** | Growth Studio: scripts, free guides, AI edit plans | New scripts and guides fail | Reels still edit: the free rule-based planner takes over when the AI fails (`video/reel/brain.py`). An admin can switch provider. |
| **WHO ICD-11 API** | ICD code search | ICD look-up fails | Only that feature. Option: keep a local copy of the ICD list. |
| **Razorpay** | Payments | People can't buy credits | Existing credits keep working. |
| **Your email provider** (SMTP) | Emails (booking notices and similar) | Emails are delayed | Nothing else is affected. |
| **Google Calendar, Facebook, Instagram, LinkedIn, YouTube** | Optional calendar links and posting/sharing | That one connection fails | Counsellors can still download and post by hand. |
| **Google Fonts** (web pages only) | The look of some web pages | Pages show a standard font | Cosmetic only. The phone app bundles its fonts. |

## 2. Only when we build or update the app (users notice nothing)

| Service | Used for | If it is down |
|---|---|---|
| **Hugging Face** | Downloads the free speech model (Whisper "small") **once, when the video editor is built**. The model is then stored inside our own image, so no reel ever contacts Hugging Face. | We can't build a new video editor until it is back; the running one keeps working. |
| **PyPI, Debian, Docker Hub** | Python packages, FFmpeg, the base image | Same: builds wait, the running app is fine. |
| **GitHub** | Our code, tests, APK builds | We can't ship updates; the app keeps running. |
| **pub.dev** | Flutter packages for the phone app | Phone builds wait. |

## 3. Already our own (no outside service)

Video editing (FFmpeg on our server), captions, Hindi font (bundled Noto Sans Devanagari), key-words captions,
music (made by our own code), sound effects, icon scenes, charts, loudness mastering, the identifier cleaner, the
inspector and the Ethics Guard. None of these call anyone else.

## Risks found and fixed on 25 December 2026
- **`av` package not pinned.** The next build would have installed av 19, which breaks the speech model: no
  captions for anyone. Now pinned below 19 (`video/requirements.txt`).
- **Speech language guessed wrong.** An English video by an Indian speaker was heard as Hindi, with 0 words. The
  editor now retries in English and Hindi, and stops with "no credit used" if it still hears nothing.

## Recommended next steps (not done yet)
1. **Keep our own copy of the speech model** (about 480 MB) in our Cloud Storage bucket, and let the build use it if
   Hugging Face is down. (Done on 25 December: the model is pinned to the exact files we tested, so it can never
   change underneath us.)
2. **Confirm database backups** are on in Supabase, and test a restore once.
3. **Local ICD list** as a fallback for the WHO API.
4. The AI providers (Anthropic, Google) can't be replaced by our own systems at the same quality today. Keeping
   two approved providers that an admin can switch between is the protection.
