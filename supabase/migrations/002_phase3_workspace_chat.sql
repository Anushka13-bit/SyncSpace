-- SyncSpace Phase 3: Real-Time Workspace Chat
-- Apply this migration in the Supabase SQL Editor or via `supabase db push` after 001.

-- ---------------------------------------------------------------------------
-- 1. Chat Messages Table
-- ---------------------------------------------------------------------------
create table if not exists public.chat_messages (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces(id) on delete cascade,
  sender_id uuid not null references public.profiles(id) on delete cascade,
  client_message_id uuid,
  content text not null
    constraint chat_messages_content_length check (char_length(trim(content)) between 1 and 4000),
  created_at timestamptz not null default now()
);

-- Index for paginated chronological history queries per workspace
create index if not exists idx_chat_messages_workspace_created
  on public.chat_messages(workspace_id, created_at desc, id desc);

-- Deduplicate retried messages from the same sender using client_message_id
create unique index if not exists idx_chat_messages_dedup
  on public.chat_messages(workspace_id, sender_id, client_message_id)
  where client_message_id is not null;

-- ---------------------------------------------------------------------------
-- 2. Row Level Security (RLS) Policies
-- ---------------------------------------------------------------------------
alter table public.chat_messages enable row level security;

drop policy if exists "Workspace members can view chat messages" on public.chat_messages;
create policy "Workspace members can view chat messages"
  on public.chat_messages for select
  using (public.is_workspace_member(workspace_id, auth.uid()));

drop policy if exists "Workspace members can send chat messages" on public.chat_messages;
create policy "Workspace members can send chat messages"
  on public.chat_messages for insert
  with check (
    sender_id = auth.uid()
    and public.is_workspace_member(workspace_id, auth.uid())
  );

drop policy if exists "Senders, owners, and admins can delete chat messages" on public.chat_messages;
create policy "Senders, owners, and admins can delete chat messages"
  on public.chat_messages for delete
  using (
    sender_id = auth.uid()
    or public.has_workspace_role(workspace_id, auth.uid(), array['owner', 'admin'])
  );
