# AI Reel Studio: deploying (not live yet)

Nothing here is switched on. The main API only adds `/v1/reels` when `REELS_ENABLED=1` and `REEL_BUCKET` are set,
and payment (₹25 per reel, Phase 6) comes first.

## When we switch it on

1. **Private bucket** (project `yourcounselor-beta`, region asia-south1), e.g. `yourcounselor-reels`:
   uniform access, public access prevention ON, lifecycle rule "delete objects older than 2 days" (backup to the
   worker's 24-hour clean-up), CORS allowing `PUT` from the app/web origins with `Content-Type`.
2. **Permissions** for the Cloud Run service account (`504294667459-compute@…`): *Storage Object Admin* on that
   bucket only, and *Service Account Token Creator* on itself (signed URLs without a key file).
3. **Migration** `db/migrations/028_reel_jobs.sql` on Supabase.
4. **Worker**: build `video/Dockerfile` (FFmpeg + faster-whisper, model baked in) and run it as a Cloud Run job or
   service with 4 vCPU / 8 GB, env `REEL_BUCKET`, the same database secret as the API, `REEL_WHISPER_MODEL=small`.
   It exits after `REEL_IDLE_EXIT` seconds with an empty queue (Cloud Run job) or keeps polling (service).
5. **API**: add `google-cloud-storage` to the API image, set `REELS_ENABLED=1` and `REEL_BUCKET`.

## Privacy

- Videos are stored only in the private bucket, under `reels/<clinician>/<job>/`; signed links last 30 minutes.
- Files are deleted after 24 hours (worker), immediately when the counsellor taps Done or deletes the reel.
  The original stays on the counsellor's phone or PC; we keep no videos.
- Deleting an account deletes its `reel_jobs` rows (cascade); its files are gone within 24 hours by the clean-up and
  the bucket lifecycle rule.
- Logs carry job ids, step names and error types only; never transcripts or names.
- The worker uses the admin's AI model (Gemini) for the editor brain when available (else the free rule-based
  editor); all on-screen text and the post caption pass the Ethics Guard.
- The upload screen requires the tick "No client appears or is named in this video".

## Verified so far

Engine, queue, worker and API tests pass locally and in CI (`video` job), including real Whisper transcription.
`GcsStorage` and the Docker image have **not** been run against real Google Cloud yet.
