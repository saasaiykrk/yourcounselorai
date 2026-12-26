-- 032: one AI reel edit a day on monthly Scale and monthly BYOK Scale (owner, 26 December 2026; app/billing.py
-- MONTH_FEATURES "reel_daily"). A row says that day's free edit (India time) was taken, by which reel job; a failed
-- edit deletes its row so it can be used again the same day. Nothing carries over. Deleted with the account.
-- Monthly BYOK Scale's 2 AI-Guided reports a month are allowance rows (plan 'byok_scale', period 'allowance'),
-- which the existing constraints already allow. Safe to run again.
create table if not exists reel_daily_use (
  clinician_id  uuid not null references clinicians(id) on delete cascade,
  day           date not null,                       -- the day in India (Asia/Kolkata)
  request_key   text not null check (char_length(request_key) <= 80),
  created_at    timestamptz not null default now(),
  primary key (clinician_id, day)
);
alter table reel_daily_use enable row level security;
