-- 021: Growth Studio, step 1 (Brand Kit). See growth-studio-kit/phase-1/P1-01-brand-kit.md and PLAN.md.
-- growth_settings: the admin's switch for the whole Growth Studio (/admin → Growth Studio). Off by default: nothing
--   shows in the app until an admin turns it on.
-- growth_brand_kits: each counsellor's own public identity for their content (name, qualification as they typed
--   it, specialties, city, colours, contact links, offer, tone). Their own details, given to be public; never
--   client data. Text fields are one JSON object checked by the server (app/growth/brand.py); photo and logo are
--   small images (JPEG, PNG or WebP, at most 400 KB) like the booking photo. Deleted with the account.
-- Run once in the Supabase SQL Editor, before deploying the backend that reads it. Safe to run again.
create table if not exists growth_settings (
  id          int primary key default 1 check (id = 1),     -- one row
  enabled     boolean not null default false,
  updated_by  uuid references clinicians(id),
  updated_at  timestamptz not null default now()
);
insert into growth_settings (id) values (1) on conflict (id) do nothing;
alter table growth_settings enable row level security;

create table if not exists growth_brand_kits (
  clinician_id   uuid primary key references clinicians(id) on delete cascade,
  kit            jsonb not null default '{}'::jsonb,
  photo          bytea,
  photo_type     text,
  photo_version  int not null default 0,
  logo           bytea,
  logo_type      text,
  logo_version   int not null default 0,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  constraint growth_brand_kits_check check (
    jsonb_typeof(kit) = 'object' and octet_length(kit::text) <= 16384
    and (photo is null or (octet_length(photo) <= 409600 and photo_type in ('image/jpeg','image/png','image/webp')))
    and (logo is null or (octet_length(logo) <= 409600 and logo_type in ('image/jpeg','image/png','image/webp'))))
);
alter table growth_brand_kits enable row level security;
