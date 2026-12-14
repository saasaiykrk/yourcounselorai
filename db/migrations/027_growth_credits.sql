-- 027: Growth Studio credits (app/billing.py, app/growth/credits.py).
-- * "growth_pack": a pack of Growth credits bought with Razorpay (default 50 for ₹1,000, valid 365 days), or granted
--   by an admin. One credit = one new script (its free guide included) or one AI remake. Its entitlement and
--   ledger rows carry report_type 'growth'.
-- * growth_topic_confirmations.points: a counsellor's own wording of a topic's 4 points (end of this file).
-- * growth_daily_use: Scale and BYOK Scale get one free script a day (India time). A row says that day's free
--   script is taken; a failed generation deletes it again. Deleted with the account.
-- Safe to run again.
alter table billing_orders drop constraint if exists billing_orders_plan_check;
alter table billing_orders add constraint billing_orders_plan_check
  check (plan in ('per_report','sub_30','sub_50','byok','print','learn','practice','byok_scale','scale','scale_extra',
                  'growth_pack'));
alter table entitlements drop constraint if exists entitlements_plan_check;
alter table entitlements add constraint entitlements_plan_check
  check (plan in ('per_report','sub_30','sub_50','byok','manual','print','learn','practice','byok_scale','scale',
                  'scale_extra','growth_pack'));

alter table billing_orders drop constraint if exists billing_orders_report_type_check;
alter table billing_orders add constraint billing_orders_report_type_check
  check (report_type in ('guided','direct','growth'));
alter table entitlements drop constraint if exists entitlements_report_type_check;
alter table entitlements add constraint entitlements_report_type_check
  check (report_type in ('guided','direct','growth'));
alter table credit_ledger drop constraint if exists credit_ledger_report_type_check;
alter table credit_ledger add constraint credit_ledger_report_type_check
  check (report_type in ('guided','direct','growth'));

create table if not exists growth_daily_use (
  clinician_id  uuid not null references clinicians(id) on delete cascade,
  day           date not null,                       -- the day in India (Asia/Kolkata)
  request_key   text not null check (char_length(request_key) <= 80),
  created_at    timestamptz not null default now(),
  primary key (clinician_id, day)
);
alter table growth_daily_use enable row level security;

-- A counsellor may reword a topic's 4 points before using it (they are responsible for their wording); null = the
-- topic bank's points. Kept with the confirmation, deleted with the account.
alter table growth_topic_confirmations add column if not exists points jsonb
  check (points is null or (jsonb_typeof(points) = 'array' and jsonb_array_length(points) = 4
                            and octet_length(points::text) <= 1200));
