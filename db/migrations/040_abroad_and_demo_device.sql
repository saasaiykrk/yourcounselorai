-- 040: counsellors outside India and demo-code protection (owner, 28 Dec 2026).
-- * A licence from outside India: registration_body 'OTHER' with the licensing body's name (e.g. "Dubai Health
--   Authority (DHA)") in registration_authority. An admin checks it by hand; the level still comes only from that check.
-- * own_crisis_lines: up to 3 crisis numbers the counsellor adds for their area, shown on their own clinical crisis card
--   as "Added by you, not checked by YourCounselor". The counsellor's own entries, never a client's.
-- * demo_redemptions.device: one demo per phone. A one-way hash of the phone's ID (never the ID itself).
-- Nothing already stored is changed. Run once in the Supabase SQL Editor, before deploying the backend. Safe to run again.
alter table clinicians drop constraint if exists clinicians_registration_body_check;
alter table clinicians add constraint clinicians_registration_body_check
  check (registration_body in ('RCI','NMC','SMC','OTHER','none'));
alter table clinicians add column if not exists registration_authority text
  check (char_length(registration_authority) between 2 and 80);
alter table clinicians add column if not exists own_crisis_lines jsonb not null default '[]'::jsonb
  check (jsonb_typeof(own_crisis_lines) = 'array' and jsonb_array_length(own_crisis_lines) <= 3);

alter table signup_leads add column if not exists registration_authority text;

alter table demo_redemptions add column if not exists device text check (device ~ '^[0-9a-f]{64}$');
create unique index if not exists demo_redemptions_device on demo_redemptions (device) where device is not null;

-- Demo videos (owner, 28 Dec 2026): links the admin pastes in the web admin (Registrations → Demo videos), e.g.
-- unlisted YouTube links. India: English and Hindi; outside India: one international video. No video is stored here.
alter table growth_settings add column if not exists demo_videos jsonb not null default '{}'::jsonb;
