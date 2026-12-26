-- 034: one credits wallet (owner, 26 December 2026; app/billing.py CREDIT_COSTS, billing_db.daily_ensure).
-- * entitlements plan 'daily': today's free credits on Scale (4) and BYOK Scale (2, once its own key is connected),
--   one row a day, from midnight to midnight India time, so they are spent first and never
--   carry over. Report type 'growth', like every credit bought since this migration.
-- Nothing already stored is changed. Safe to run again.
alter table entitlements drop constraint if exists entitlements_plan_check;
alter table entitlements add constraint entitlements_plan_check
  check (plan in ('per_report','sub_30','sub_50','byok','manual','print','learn','practice','byok_scale','scale',
                  'scale_extra','growth_pack','reel_pack','launch','daily'));
create index if not exists entitlements_daily on entitlements (clinician_id, starts_at) where plan = 'daily';

