-- 026: Growth Studio, step 6 (free guides). One guide per approved script: the guide's content (rendered to PDF on
-- request; no file is stored), its score and the Ethics Guard's answer. Public education content; never client
-- data. Deleted with the account. Safe to run again.
create table if not exists growth_handouts (
  id             uuid primary key default gen_random_uuid(),
  clinician_id   uuid not null references clinicians(id) on delete cascade,
  script_id      uuid not null unique references growth_scripts(id) on delete cascade,
  keyword        text not null check (keyword ~ '^[A-Z]{3,10}$'),
  language       text not null check (language in ('en','hi','hinglish')),
  handout        jsonb not null check (jsonb_typeof(handout) = 'object' and octet_length(handout::text) <= 49152),
  score          jsonb,
  guard          jsonb,
  pages          int not null default 0,
  skill_version  text not null check (char_length(skill_version) <= 20),
  rules_version  text not null check (char_length(rules_version) <= 20),
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now()
);
create index if not exists growth_handouts_clinician on growth_handouts (clinician_id, created_at desc);
alter table growth_handouts enable row level security;
