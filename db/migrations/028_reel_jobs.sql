-- 028: AI Reel Studio jobs (video/reel/jobs.py, video/docs/IMPLEMENTATION_PLAN.md).
-- One row per reel a counsellor asks us to edit. The video files live in private storage (never in the database);
-- `source_key` and `outputs` hold storage keys only. A worker claims queued jobs with FOR UPDATE SKIP LOCKED,
-- retries up to 3 times, and files are deleted when `expires_at` passes (24 hours) or when the counsellor taps Done.
-- 'awaiting_review' = the spelling check (continues by itself after 10 minutes). Deleted with the account.
-- Safe to run again.
create table if not exists reel_jobs (
  id            uuid primary key default gen_random_uuid(),
  clinician_id  uuid not null references clinicians(id) on delete cascade,
  status        text not null default 'awaiting_upload'
                check (status in ('awaiting_upload','queued','running','awaiting_review','done','failed','expired')),
  mode          text not null default 'edited' check (mode in ('edited','full')),
  options       jsonb not null default '{}'::jsonb,           -- style, caption language/style, end card…
  source_key    text not null check (char_length(source_key) <= 200),
  step          text,                                          -- current pipeline step, for the progress screen
  attempts      int  not null default 0,
  error         text check (error is null or char_length(error) <= 300),   -- a message safe to show the counsellor
  report        jsonb,                                         -- counts, timings, quality checks; never text
  outputs       jsonb,                                         -- {"reel_1080": key, "reel_720": key, "cover": key}
  claimed_at    timestamptz,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now(),
  expires_at    timestamptz not null default now() + interval '24 hours'
);
create index if not exists reel_jobs_queue_idx on reel_jobs (status, created_at) where status in ('queued','running','awaiting_review');
create index if not exists reel_jobs_owner_idx on reel_jobs (clinician_id, created_at desc);
alter table reel_jobs enable row level security;
