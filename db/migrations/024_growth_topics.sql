-- 024: Growth Studio, step 4 (topic banks). The topics themselves are files (app/growth/rules/topic-banks/); these
-- tables hold what changes per counsellor or by an admin. Owner's decision (CLAUDE.md "Growth Studio"): each
-- counsellor confirms a topic's 4 points before using it; a sensitive topic needs a second confirmation.
-- growth_topic_confirmations: which topic (and which version of it) a counsellor confirmed.
-- growth_topic_usage: which topic a counsellor used, with the hook family, for "Today's 5" rotation (no content).
-- growth_topic_hidden: topics an admin hid for everyone.
-- Counsellor rows are deleted with the account. Safe to run again.
create table if not exists growth_topic_confirmations (
  clinician_id   uuid not null references clinicians(id) on delete cascade,
  topic_id       text not null check (topic_id ~ '^[A-Z]{2,4}-\d{3}$'),
  topic_version  int not null,
  sensitive_ack  boolean not null default false,
  confirmed_at   timestamptz not null default now(),
  primary key (clinician_id, topic_id)
);
create table if not exists growth_topic_usage (
  id             bigint generated always as identity primary key,
  clinician_id   uuid not null references clinicians(id) on delete cascade,
  topic_id       text not null check (topic_id ~ '^[A-Z]{2,4}-\d{3}$'),
  hook_family    text check (char_length(hook_family) <= 30),
  city           text check (char_length(city) <= 60),
  used_at        timestamptz not null default now()
);
create index if not exists growth_topic_usage_clinician on growth_topic_usage (clinician_id, used_at desc);
create index if not exists growth_topic_usage_city on growth_topic_usage (lower(city), used_at desc);
create table if not exists growth_topic_hidden (
  topic_id   text primary key check (topic_id ~ '^[A-Z]{2,4}-\d{3}$'),
  hidden_by  uuid references clinicians(id),
  hidden_at  timestamptz not null default now()
);
alter table growth_topic_confirmations enable row level security;
alter table growth_topic_usage enable row level security;
alter table growth_topic_hidden enable row level security;
