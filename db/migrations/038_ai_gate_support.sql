-- 038: the AI safety gate and support tickets (owner, 27 Dec 2026; app/ai_gate.py, docs/AI-LIMITS.md).
-- Counts, times and short error codes only: never what was written. The network is a hash, never the address.

create table if not exists ai_gate_settings (
  id          smallint primary key check (id = 1),
  limits      jsonb not null default '{}'::jsonb,
  features    jsonb not null default '{}'::jsonb,
  updated_by  uuid,
  updated_at  timestamptz not null default now()
);

create table if not exists ai_attempts (
  id            uuid primary key default gen_random_uuid(),
  clinician_id  uuid not null references clinicians(id) on delete cascade,
  feature       text not null check (feature in ('scripts','guides','videos','consult')),
  outcome       text not null check (outcome in ('started','ok','failed','refused','limited','cleared')),
  own_key       boolean not null default false,
  net           text check (char_length(net) <= 32),
  error         text check (char_length(error) <= 60),
  created_at    timestamptz not null default now(),
  finished_at   timestamptz
);
create index if not exists ai_attempts_by_clinician on ai_attempts (clinician_id, created_at desc);
create index if not exists ai_attempts_by_net on ai_attempts (net, created_at desc);
create index if not exists ai_attempts_by_time on ai_attempts (created_at desc);

create table if not exists ai_inflight (
  clinician_id  uuid primary key references clinicians(id) on delete cascade,
  started_at    timestamptz not null
);

create table if not exists ai_blocks (
  id            uuid primary key default gen_random_uuid(),
  clinician_id  uuid not null references clinicians(id) on delete cascade,
  reason        text not null check (reason in ('failures','misuse')),
  until         timestamptz,                    -- null: until an admin switches it back on
  created_at    timestamptz not null default now(),
  cleared_at    timestamptz,
  cleared_by    uuid
);
create index if not exists ai_blocks_open on ai_blocks (clinician_id) where cleared_at is null;

create table if not exists ai_pauses (
  id          uuid primary key default gen_random_uuid(),
  reason      text not null check (reason in ('failures','spend')),
  until       timestamptz not null,
  detail      jsonb not null default '{}'::jsonb,
  created_at  timestamptz not null default now(),
  cleared_at  timestamptz,
  cleared_by  uuid
);

create table if not exists admin_alerts (
  id            uuid primary key default gen_random_uuid(),
  kind          text not null check (char_length(kind) <= 30),
  title         text not null check (char_length(title) <= 120),
  message       text not null check (char_length(message) <= 1000),
  detail        jsonb not null default '{}'::jsonb,
  created_at    timestamptz not null default now(),
  dismissed_at  timestamptz,
  dismissed_by  uuid
);
create index if not exists admin_alerts_open on admin_alerts (created_at desc) where dismissed_at is null;

-- Report a problem (the app) and the gate's automatic tickets. The user's own contact details, never client details.
create table if not exists support_tickets (
  id             uuid primary key default gen_random_uuid(),
  clinician_id   uuid references clinicians(id) on delete cascade,
  user_id        uuid,                           -- the signed-in user (also before registration)
  source         text not null check (source in ('user','auto')),
  name           text check (char_length(name) <= 120),
  email          text check (char_length(email) <= 200),
  mobile         text check (char_length(mobile) <= 20),
  screen         text check (char_length(screen) <= 60),
  error_code     text check (char_length(error_code) <= 60),
  error_message  text check (char_length(error_message) <= 300),
  note           text check (char_length(note) <= 1000),
  app_version    text check (char_length(app_version) <= 30),
  device         text check (char_length(device) <= 60),
  status         text not null default 'open' check (status in ('open','in_progress','resolved')),
  priority       text not null default 'normal' check (priority in ('normal','high','urgent')),
  assigned_to    uuid,                           -- a support team member (support_staff) or an admin
  resolved_at    timestamptz,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now()
);
create index if not exists support_tickets_by_status on support_tickets (status, created_at desc);
create index if not exists support_tickets_by_user on support_tickets (user_id, created_at desc);

-- What happened to a ticket and who did it: status changes, assignments, priority, internal notes.
create table if not exists support_ticket_events (
  id          uuid primary key default gen_random_uuid(),
  ticket_id   uuid not null references support_tickets(id) on delete cascade,
  actor_id    uuid,
  actor_email text check (char_length(actor_email) <= 200),
  action      text not null check (action in ('created','status','assigned','priority','note')),
  detail      text check (char_length(detail) <= 1000),
  created_at  timestamptz not null default now()
);
create index if not exists support_ticket_events_by_ticket on support_ticket_events (ticket_id, created_at);

-- The support team: people who may use the Support portal (/support) and nothing else. Admins always may.
create table if not exists support_staff (
  user_id     uuid primary key,
  email       text not null check (char_length(email) <= 200),
  added_by    uuid,
  created_at  timestamptz not null default now()
);

alter table ai_gate_settings enable row level security;
alter table ai_attempts enable row level security;
alter table ai_inflight enable row level security;
alter table ai_blocks enable row level security;
alter table ai_pauses enable row level security;
alter table admin_alerts enable row level security;
alter table support_tickets enable row level security;
alter table support_ticket_events enable row level security;
alter table support_staff enable row level security;
