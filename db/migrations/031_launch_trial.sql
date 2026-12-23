-- 031: Launch Trial (app/billing.py "launch"): one month at a launch price, once per account. Its own plan row
-- gives access; child rows hold its AI-Guided reports (plan 'launch', period 'allowance') and its Complete reels
-- (plan 'reel_pack' + 'growth_pack', parent = the plan row), so a refund or deactivation ends them too.
-- Safe to run again.
alter table billing_orders drop constraint if exists billing_orders_plan_check;
alter table billing_orders add constraint billing_orders_plan_check
  check (plan in ('per_report','sub_30','sub_50','byok','print','learn','practice','byok_scale','scale','scale_extra',
                  'growth_pack','reel_pack','launch'));
alter table entitlements drop constraint if exists entitlements_plan_check;
alter table entitlements add constraint entitlements_plan_check
  check (plan in ('per_report','sub_30','sub_50','byok','manual','print','learn','practice','byok_scale','scale',
                  'scale_extra','growth_pack','reel_pack','launch'));
alter table billing_orders drop constraint if exists billing_orders_period_check;
alter table billing_orders add constraint billing_orders_period_check
  check ((plan in ('learn','practice','launch','byok_scale','scale')) = (period is not null) and
         (period is null or period in ('month','year')));
