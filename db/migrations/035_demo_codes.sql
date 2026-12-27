-- 035: webinar demo codes (owner, 27 December 2026; app/demo.py, app/demo_db.py).
-- * demo_codes: a code the admin makes in the web admin (Demos): how many sign-ups in all and per day (India time),
--   when it can be used, how many Growth Studio credits it gives and for how many hours. Switch it off at any time.
-- * demo_redemptions: one demo per account and per mobile number. While it runs the counsellor (verified or not) has
--   Growth Studio with the demo's credits and a demo booking page (demo-xxxx: hidden from search, 5 test bookings,
--   emails to the counsellor only). Never the clinical assistant or AI-Guided reports: those need verification.
--   paid_at: a plan was bought (the demo page and its test bookings are removed then).
--   cleaned_at: the demo page and its test bookings were removed (on payment, or 7 days after the demo ends).
--   The account itself is never deleted.
-- * entitlements plan 'demo': the demo's credits, ending with the demo.
-- Nothing already stored is changed. Safe to run again.
create table if not exists demo_codes (
  id            uuid primary key default gen_random_uuid(),
  code          text not null unique check (code ~ '^[A-Z0-9-]{3,32}$'),
  label         text not null default '' check (char_length(label) <= 80),
  max_signups   int  not null check (max_signups between 1 and 100000),
  daily_limit   int  check (daily_limit is null or daily_limit between 1 and 100000),
  starts_at     timestamptz not null,
  ends_at       timestamptz not null,
  credits       int  not null default 4 check (credits between 0 and 100),
  hours         int  not null default 24 check (hours between 1 and 168),
  enabled       boolean not null default true,
  created_by    uuid references clinicians(id) on delete set null,
  created_at    timestamptz not null default now(),
  check (ends_at > starts_at)
);
alter table demo_codes enable row level security;

create table if not exists demo_redemptions (
  id            uuid primary key default gen_random_uuid(),
  code_id       uuid not null references demo_codes(id) on delete cascade,
  clinician_id  uuid not null unique references clinicians(id) on delete cascade,
  mobile        text not null unique,
  starts_at     timestamptz not null default now(),
  ends_at       timestamptz not null,
  paid_at       timestamptz,
  cleaned_at    timestamptz,
  created_at    timestamptz not null default now()
);
create index if not exists demo_redemptions_code on demo_redemptions (code_id, created_at);
alter table demo_redemptions enable row level security;

alter table entitlements drop constraint if exists entitlements_plan_check;
alter table entitlements add constraint entitlements_plan_check
  check (plan in ('per_report','sub_30','sub_50','byok','manual','print','learn','practice','byok_scale','scale',
                  'scale_extra','growth_pack','reel_pack','launch','daily','demo'));
