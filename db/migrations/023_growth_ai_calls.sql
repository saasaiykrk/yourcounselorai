-- 023: Growth Studio, step P1-02 (AI core). One row per model call Growth Studio makes: which prompt and version,
-- which model, tokens and time. Never the text sent or received. For the costs dashboard and plan limits (P1-14).
-- Deleted with the account. Safe to run again.
create table if not exists growth_ai_calls (
  id             bigint generated always as identity primary key,
  clinician_id   uuid references clinicians(id) on delete cascade,
  skill          text not null check (char_length(skill) <= 40),
  skill_version  text not null check (char_length(skill_version) <= 20),
  model          text not null check (char_length(model) <= 80),
  ok             boolean not null,
  input_tokens   int not null default 0,
  output_tokens  int not null default 0,
  latency_ms     int not null default 0,
  created_at     timestamptz not null default now()
);
create index if not exists growth_ai_calls_clinician on growth_ai_calls (clinician_id, created_at desc);
alter table growth_ai_calls enable row level security;
