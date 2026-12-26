-- 033: LinkedIn outreach list (web admin → Outreach; app/outreach/). Admins only: people already connected to the
-- owner on LinkedIn, from the file LinkedIn gives the owner. Only name, job title, company, profile link,
-- connection date, status and times are kept; never an email address. New tables only. Nothing here is clinical
-- or about clients. Only the backend's service role reads these tables. Safe to run again.

create table if not exists outreach_people (
  id            uuid primary key default gen_random_uuid(),
  profile_url   text not null unique,               -- one form per profile (app/outreach/core.py)
  code          text not null unique,               -- goes in this person's demo link, so a booking finds them
  first_name    text not null default '',
  name          text not null default '',
  title         text not null default '',
  company       text not null default '',
  likely        boolean not null default false,     -- the job title or name says psychologist, counsellor...
  connected_on  date not null,
  status        text not null default 'todo'
                check (status in ('check', 'todo', 'active', 'replied', 'booked', 'not_interested', 'skipped', 'finished')),
  steps         int not null default 0 check (steps between 0 and 3),   -- messages sent so far
  last_sent_at  timestamptz,
  demo_on       date,
  crm_state     text not null default '' check (crm_state in ('', 'pending', 'sent')),
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);

-- One row per message marked as sent. When a person is deleted the row stays without them, so the daily count is right.
create table if not exists outreach_messages (
  id            uuid primary key default gen_random_uuid(),
  person_id     uuid references outreach_people(id) on delete set null,
  step          int not null check (step between 1 and 3),
  sent_at       timestamptz not null default now(),
  sent_by       uuid references clinicians(id) on delete set null,
  unique (person_id, step)                          -- the same message is never recorded twice for one person
);
create index if not exists outreach_messages_day on outreach_messages (sent_at);

create table if not exists outreach_settings (
  id            int primary key default 1 check (id = 1),
  data          jsonb not null default '{}',
  updated_by    uuid references clinicians(id) on delete set null,
  updated_at    timestamptz not null default now()
);

alter table outreach_people   enable row level security;
alter table outreach_messages enable row level security;
alter table outreach_settings enable row level security;
