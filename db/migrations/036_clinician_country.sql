-- 036: the clinician's country, chosen at sign-up (owner, 27 Dec 2026). It sets their prices (India: ₹; anywhere
-- else: US dollars, once the admin has set a rate) and the Growth Studio helpline country when the Brand Kit has
-- none. Accounts without one keep the old rule: the mobile number's country code. Locked after a first payment
-- (app/main.py), so prices can't be switched back and forth. A ₹ payment made with a card from outside India is still
-- refunded (billing_api._finish).
alter table clinicians add column if not exists country text check (country ~ '^[A-Z]{2}$');
alter table signup_leads add column if not exists country text check (country ~ '^[A-Z]{2}$');
