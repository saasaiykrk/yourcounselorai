-- 039: the AI safety gate, round 2 (owner, 27 Dec 2026; app/ai_gate.py, docs/AI-LIMITS.md).
-- Videos and Consult inside the limits, stops that lift when their ticket is resolved, pauses until an admin resumes,
-- "Allow for today", alert emails at most a few an hour, counts of blocked public requests. Counts and times only.

alter table ai_gate_settings add column if not exists overrides jsonb not null default '{}'::jsonb;

alter table ai_attempts add column if not exists units numeric not null default 0;   -- video minutes

-- One request at a time per lane (writing, consult), not per account.
alter table ai_inflight add column if not exists lane text not null default 'writing'
  check (lane in ('writing','consult'));
alter table ai_inflight drop constraint if exists ai_inflight_pkey;
alter table ai_inflight add primary key (clinician_id, lane);

alter table ai_blocks add column if not exists scope text not null default 'ai' check (scope in ('ai','videos','all'));
alter table ai_blocks add column if not exists ticket_id uuid references support_tickets(id) on delete set null;
alter table ai_blocks add column if not exists reminded_at timestamptz;
create index if not exists ai_blocks_by_ticket on ai_blocks (ticket_id) where cleared_at is null;

alter table ai_pauses add column if not exists scope text not null default 'ai' check (scope in ('ai','videos'));
alter table ai_pauses alter column until drop not null;        -- null: until an admin presses Resume now

alter table admin_alerts add column if not exists key text check (char_length(key) <= 120);
alter table admin_alerts add column if not exists emailed_at timestamptz;
create index if not exists admin_alerts_by_key on admin_alerts (key) where dismissed_at is null;

-- Sign-up and booking requests refused by the per-network limits, counted per day (no addresses).
create table if not exists public_blocks (
  day  date not null,
  grp  text not null check (char_length(grp) <= 30),
  n    int  not null default 0,
  primary key (day, grp)
);
alter table public_blocks enable row level security;
