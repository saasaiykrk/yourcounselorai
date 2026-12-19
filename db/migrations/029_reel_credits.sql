-- 029: AI Reel Studio credits (app/billing.py "reel_pack": one edited reel for ₹25, valid 30 days, or granted by an
-- admin). Entitlement and ledger rows carry report_type 'reel'. A Complete reel also grants one Growth credit (script
-- + free guide). billing_orders.quantity: Complete reels bought in one payment. Safe to run again.
alter table billing_orders add column if not exists quantity int not null default 1
  check (quantity between 1 and 50);
alter table billing_orders drop constraint if exists billing_orders_plan_check;
alter table billing_orders add constraint billing_orders_plan_check
  check (plan in ('per_report','sub_30','sub_50','byok','print','learn','practice','byok_scale','scale','scale_extra',
                  'growth_pack','reel_pack'));
alter table entitlements drop constraint if exists entitlements_plan_check;
alter table entitlements add constraint entitlements_plan_check
  check (plan in ('per_report','sub_30','sub_50','byok','manual','print','learn','practice','byok_scale','scale',
                  'scale_extra','growth_pack','reel_pack'));
alter table billing_orders drop constraint if exists billing_orders_report_type_check;
alter table billing_orders add constraint billing_orders_report_type_check
  check (report_type in ('guided','direct','growth','reel'));
alter table entitlements drop constraint if exists entitlements_report_type_check;
alter table entitlements add constraint entitlements_report_type_check
  check (report_type in ('guided','direct','growth','reel'));
alter table credit_ledger drop constraint if exists credit_ledger_report_type_check;
alter table credit_ledger add constraint credit_ledger_report_type_check
  check (report_type in ('guided','direct','growth','reel'));
