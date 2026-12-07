-- SyncSpace Phase 8: Real-Time Persistent Notifications
-- Apply this migration in the Supabase SQL Editor or via `supabase db push` after 005.

-- ---------------------------------------------------------------------------
-- 1. Notifications Table
-- ---------------------------------------------------------------------------
create table if not exists public.notifications (
  id uuid primary key default gen_random_uuid(),
  recipient_id uuid not null references public.profiles(id) on delete cascade,
  workspace_id uuid references public.workspaces(id) on delete cascade,
  actor_id uuid references public.profiles(id) on delete set null,
  type text not null
    constraint notifications_type_check check (
      type in ('workspace_invitation', 'task_assigned', 'workspace_message', 'workspace_activity')
    ),
  title text not null
    constraint notifications_title_nonempty check (char_length(trim(title)) between 1 and 200),
  body text not null default '',
  metadata jsonb not null default '{}'::jsonb,
  is_read boolean not null default false,
  read_at timestamptz,
  created_at timestamptz not null default now()
);

create index if not exists idx_notifications_recipient_created
  on public.notifications(recipient_id, created_at desc);

create index if not exists idx_notifications_recipient_unread
  on public.notifications(recipient_id)
  where is_read = false;

-- ---------------------------------------------------------------------------
-- 2. Helper to resolve a registered user's profile ID by email for invites
-- ---------------------------------------------------------------------------
create or replace function public.find_profile_id_by_email(target_email text)
returns uuid
language sql
stable
security definer
set search_path = public, auth
as $$
  select u.id
  from auth.users u
  where lower(u.email) = lower(trim(target_email))
  limit 1;
$$;

-- ---------------------------------------------------------------------------
-- 3. Row Level Security (RLS) Policies
-- ---------------------------------------------------------------------------
alter table public.notifications enable row level security;

drop policy if exists "Users can view their own notifications" on public.notifications;
create policy "Users can view their own notifications"
  on public.notifications for select
  using (auth.uid() = recipient_id);

drop policy if exists "Users can update their own notifications" on public.notifications;
create policy "Users can update their own notifications"
  on public.notifications for update
  using (auth.uid() = recipient_id)
  with check (auth.uid() = recipient_id);

drop policy if exists "Users can delete their own notifications" on public.notifications;
create policy "Users can delete their own notifications"
  on public.notifications for delete
  using (auth.uid() = recipient_id);
