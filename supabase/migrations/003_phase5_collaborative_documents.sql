-- SyncSpace Phase 5: Collaborative Code Documents & Yjs Persistence
-- Apply this migration in the Supabase SQL Editor or via `supabase db push` after 002.

-- ---------------------------------------------------------------------------
-- 1. Documents Table
-- ---------------------------------------------------------------------------
create table if not exists public.documents (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces(id) on delete cascade,
  title text not null
    constraint documents_title_length check (char_length(trim(title)) between 1 and 120),
  language text not null default 'typescript'
    constraint documents_language_check check (
      language in ('typescript', 'javascript', 'python', 'json', 'html', 'css', 'markdown', 'plaintext')
    ),
  yjs_state bytea,
  created_by uuid not null references public.profiles(id) on delete cascade,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists idx_documents_workspace_updated
  on public.documents(workspace_id, updated_at desc);

drop trigger if exists trg_documents_updated_at on public.documents;
create trigger trg_documents_updated_at
  before update on public.documents
  for each row
  execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- 2. Row Level Security (RLS) Policies
-- ---------------------------------------------------------------------------
alter table public.documents enable row level security;

drop policy if exists "Workspace members can view documents" on public.documents;
create policy "Workspace members can view documents"
  on public.documents for select
  using (public.is_workspace_member(workspace_id, auth.uid()));

drop policy if exists "Workspace members can create documents" on public.documents;
create policy "Workspace members can create documents"
  on public.documents for insert
  with check (
    created_by = auth.uid()
    and public.is_workspace_member(workspace_id, auth.uid())
  );

drop policy if exists "Workspace members can update documents" on public.documents;
create policy "Workspace members can update documents"
  on public.documents for update
  using (public.is_workspace_member(workspace_id, auth.uid()))
  with check (public.is_workspace_member(workspace_id, auth.uid()));

drop policy if exists "Creators, owners, and admins can delete documents" on public.documents;
create policy "Creators, owners, and admins can delete documents"
  on public.documents for delete
  using (
    created_by = auth.uid()
    or public.has_workspace_role(workspace_id, auth.uid(), array['owner', 'admin'])
  );
