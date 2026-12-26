-- 033: Growth Studio's daily pack (owner, 26 December 2026; app/billing.py "pdf_daily", "byok_growth").
-- * guide_daily_use: Scale (monthly and yearly) gets one free-guide PDF a day (India time), for one of their own
--   scripts or a remake; a script's first free guide stays part of that script. A row says that day's PDF was taken;
--   a failed generation deletes it again. Nothing carries over.
-- * byok_day_use: BYOK Scale's scripts and free guides run on the counsellor's own Gemini key, with no credits; one
--   row per AI script or guide, for a quiet safety cap of 30 a day (India time). A failed generation deletes its row.
-- Both are deleted with the account. Safe to run again.
create table if not exists guide_daily_use (
  clinician_id  uuid not null references clinicians(id) on delete cascade,
  day           date not null,                       -- the day in India (Asia/Kolkata)
  request_key   text not null check (char_length(request_key) <= 80),
  created_at    timestamptz not null default now(),
  primary key (clinician_id, day)
);
alter table guide_daily_use enable row level security;

create table if not exists byok_day_use (
  clinician_id  uuid not null references clinicians(id) on delete cascade,
  day           date not null,                       -- the day in India (Asia/Kolkata)
  request_key   text not null check (char_length(request_key) <= 80),
  created_at    timestamptz not null default now(),
  primary key (clinician_id, request_key)
);
create index if not exists byok_day_use_day on byok_day_use (clinician_id, day);
alter table byok_day_use enable row level security;
