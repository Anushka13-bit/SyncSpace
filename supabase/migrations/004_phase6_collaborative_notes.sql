-- SyncSpace Phase 6: Collaborative Notes (extending shared documents infrastructure)
-- Apply this migration in the Supabase SQL Editor or via `supabase db push` after 003.

alter table public.documents
  add column if not exists doc_type text not null default 'code'
    constraint documents_doc_type_check check (doc_type in ('code', 'note'));

alter table public.documents
  add column if not exists last_edited_by uuid references public.profiles(id) on delete set null;

create index if not exists idx_documents_workspace_type_updated
  on public.documents(workspace_id, doc_type, updated_at desc);
