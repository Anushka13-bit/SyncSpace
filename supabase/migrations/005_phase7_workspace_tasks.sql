-- SyncSpace Phase 7: Workspace Task Management & Activity History
-- Apply this migration in the Supabase SQL Editor or via `supabase db push` after 004.

-- ---------------------------------------------------------------------------
-- 1. Tasks Table
-- ---------------------------------------------------------------------------
create table if not exists public.tasks (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces(id) on delete cascade,
  title text not null
    constraint tasks_title_length check (char_length(trim(title)) between 1 and 160),
  description text not null default ''
    constraint tasks_description_length check (char_length(description) <= 4000),
  status text not null default 'todo'
    constraint tasks_status_check check (status in ('todo', 'in_progress', 'completed')),
  priority text not null default 'medium'
    constraint tasks_priority_check check (priority in ('low', 'medium', 'high', 'urgent')),
  position integer not null default 0,
  due_date date,
  assignee_id uuid references public.profiles(id) on delete set null,
  created_by uuid not null references public.profiles(id) on delete cascade,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists idx_tasks_workspace_status_pos
  on public.tasks(workspace_id, status, position, created_at);

create index if not exists idx_tasks_assignee_id
  on public.tasks(assignee_id);

drop trigger if exists trg_tasks_updated_at on public.tasks;
create trigger trg_tasks_updated_at
  before update on public.tasks
  for each row
  execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- 2. Task Activity History Table
-- ---------------------------------------------------------------------------
create table if not exists public.task_activities (
  id uuid primary key default gen_random_uuid(),
  task_id uuid not null references public.tasks(id) on delete cascade,
  workspace_id uuid not null references public.workspaces(id) on delete cascade,
  actor_id uuid not null references public.profiles(id) on delete cascade,
  action text not null
    constraint task_activities_action_check check (
      action in ('created', 'updated', 'moved', 'assigned', 'unassigned')
    ),
  details jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create index if not exists idx_task_activities_task_created
  on public.task_activities(task_id, created_at desc);

create index if not exists idx_task_activities_workspace_created
  on public.task_activities(workspace_id, created_at desc);

-- ---------------------------------------------------------------------------
-- 3. Row Level Security (RLS) Policies
-- ---------------------------------------------------------------------------
alter table public.tasks enable row level security;
alter table public.task_activities enable row level security;

drop policy if exists "Workspace members can view tasks" on public.tasks;
create policy "Workspace members can view tasks"
  on public.tasks for select
  using (public.is_workspace_member(workspace_id, auth.uid()));

drop policy if exists "Workspace members can create tasks" on public.tasks;
create policy "Workspace members can create tasks"
  on public.tasks for insert
  with check (
    created_by = auth.uid()
    and public.is_workspace_member(workspace_id, auth.uid())
  );

drop policy if exists "Workspace members can update tasks" on public.tasks;
create policy "Workspace members can update tasks"
  on public.tasks for update
  using (public.is_workspace_member(workspace_id, auth.uid()))
  with check (public.is_workspace_member(workspace_id, auth.uid()));

drop policy if exists "Creators, owners, and admins can delete tasks" on public.tasks;
create policy "Creators, owners, and admins can delete tasks"
  on public.tasks for delete
  using (
    created_by = auth.uid()
    or public.has_workspace_role(workspace_id, auth.uid(), array['owner', 'admin'])
  );

drop policy if exists "Workspace members can view task activities" on public.task_activities;
create policy "Workspace members can view task activities"
  on public.task_activities for select
  using (public.is_workspace_member(workspace_id, auth.uid()));

drop policy if exists "Workspace members can record task activities" on public.task_activities;
create policy "Workspace members can record task activities"
  on public.task_activities for insert
  with check (
    actor_id = auth.uid()
    and public.is_workspace_member(workspace_id, auth.uid())
  );
