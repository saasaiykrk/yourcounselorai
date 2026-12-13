-- 025: Growth Studio, step 5 (script engine). A counsellor's reel scripts: the generated (and then edited) script,
-- its quality score and the Ethics Guard's answer. Marketing content written for the public, checked by the
-- identifier cleaner and the guard before it is saved; never client data. Deleted with the account. Safe to run again.
create table if not exists growth_scripts (
  id             uuid primary key default gen_random_uuid(),
  clinician_id   uuid not null references clinicians(id) on delete cascade,
  topic_id       text not null check (topic_id ~ '^[A-Z]{2,4}-\d{3}$'),
  topic_version  int not null,
  hook_family    text not null check (char_length(hook_family) <= 30),
  language       text not null check (language in ('en','hi','hinglish')),
  keyword        text not null check (keyword ~ '^[A-Z]{3,10}$'),
  script         jsonb not null check (jsonb_typeof(script) = 'object' and octet_length(script::text) <= 32768),
  score          jsonb,
  guard          jsonb,
  status         text not null default 'draft' check (status in ('draft','approved')),
  skill_version  text not null check (char_length(skill_version) <= 20),
  rules_version  text not null check (char_length(rules_version) <= 20),
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  approved_at    timestamptz
);
create index if not exists growth_scripts_clinician on growth_scripts (clinician_id, created_at desc);
alter table growth_scripts enable row level security;
