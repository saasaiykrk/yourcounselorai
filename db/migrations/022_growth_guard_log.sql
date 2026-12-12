-- 022: Growth Studio, step P1-12 (Ethics Guard). One row per rule the guard applied to a counsellor's content:
-- blocked, warned, or a warning the counsellor dismissed. Rule ids and the rules version only; never the content and
-- never an identifier value (CLAUDE.md rule 5). Deleted with the account. Safe to run again.
create table if not exists growth_guard_log (
  id             bigint generated always as identity primary key,
  clinician_id   uuid not null references clinicians(id) on delete cascade,
  kind           text not null check (kind in ('script','caption','handout','lead_page','bio','gmb_description',
                                               'gmb_post','review_reply')),
  rule           text not null check (char_length(rule) <= 40),
  action         text not null check (action in ('blocked','warned','dismissed')),
  rules_version  text not null check (char_length(rules_version) <= 20),
  created_at     timestamptz not null default now()
);
create index if not exists growth_guard_log_clinician on growth_guard_log (clinician_id, created_at desc);
alter table growth_guard_log enable row level security;
