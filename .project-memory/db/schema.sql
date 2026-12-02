-- ============================================================================
-- .project-memory/db/schema.sql — Mémoire projet & Journal d'audit Zero-Trust
-- @author @hopsyder — Nexus Partners (https://nexus-partners.xyz)
-- PostgreSQL / Supabase — Row-Level Security (RLS) activé et forcé par défaut
-- ============================================================================

-- 1. Table principale de mémoire projet (isolée par project_id et owner_id)
create table if not exists project_memory (
  id uuid primary key default gen_random_uuid(),
  project_id text not null default current_setting('app.project_id', true),
  owner_id uuid not null default auth.uid(),
  kind text not null check (kind in ('map', 'state', 'refusal', 'error', 'success', 'decision')),
  title text not null check (char_length(title) between 1 and 300),
  content text not null check (char_length(content) <= 65536),
  tags text[] not null default '{}',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists idx_memory_project_kind on project_memory(project_id, kind);
create index if not exists idx_memory_owner on project_memory(owner_id);
create index if not exists idx_memory_tags on project_memory using gin(tags);

-- Activation stricte du Row-Level Security (RLS)
alter table project_memory enable row level security;
alter table project_memory force row level security;

drop policy if exists project_memory_select_own on project_memory;
create policy project_memory_select_own on project_memory
  for select
  to authenticated
  using (
    owner_id = (select auth.uid())
    and (
      current_setting('app.project_id', true) is null
      or project_id = current_setting('app.project_id', true)
    )
  );

drop policy if exists project_memory_insert_own on project_memory;
create policy project_memory_insert_own on project_memory
  for insert
  to authenticated
  with check (owner_id = (select auth.uid()));

drop policy if exists project_memory_update_own on project_memory;
create policy project_memory_update_own on project_memory
  for update
  to authenticated
  using (owner_id = (select auth.uid()))
  with check (owner_id = (select auth.uid()));

drop policy if exists project_memory_delete_own on project_memory;
create policy project_memory_delete_own on project_memory
  for delete
  to authenticated
  using (owner_id = (select auth.uid()));

-- 2. Journal d'audit de sécurité append-only (traçabilité des blocages Zero-Trust)
create table if not exists security_audit_log (
  id uuid primary key default gen_random_uuid(),
  project_id text not null,
  actor_id uuid default auth.uid(),
  agent_role text not null default 'default',
  tool_name text not null,
  decision text not null check (decision in ('ALLOW', 'BLOCK', 'WARN_PROMPT_INJECTION')),
  rule_id text not null,
  target text,
  reason text not null,
  created_at timestamptz not null default now()
);

create index if not exists idx_security_audit_project_ts on security_audit_log(project_id, created_at desc);

alter table security_audit_log enable row level security;
alter table security_audit_log force row level security;

-- Lecture et insertion autorisées au propriétaire ; aucune policy UPDATE/DELETE (journal immuable)
drop policy if exists security_audit_select_own on security_audit_log;
create policy security_audit_select_own on security_audit_log
  for select
  to authenticated
  using (actor_id = (select auth.uid()));

drop policy if exists security_audit_insert_own on security_audit_log;
create policy security_audit_insert_own on security_audit_log
  for insert
  to authenticated
  with check (actor_id = (select auth.uid()));

-- 3. Vue d'accès rapide pour le réveil (hérite du RLS de l'appelant via security_invoker)
create or replace view v_wake_context
with (security_invoker = true) as
select project_id, kind, title, content, updated_at
from project_memory
where kind in ('map', 'state', 'refusal')
order by updated_at desc;
