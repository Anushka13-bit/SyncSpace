-- SyncSpace Phase 2: Authentication, User Profiles, Workspaces, Roles & Invitations
-- Apply this migration in the Supabase SQL Editor or via `supabase db push`.

-- Enable pgcrypto / gen_random_uuid() if not already enabled
create extension if not exists pgcrypto;

-- ---------------------------------------------------------------------------
-- 1. Helper trigger function for automatic updated_at timestamps
-- ---------------------------------------------------------------------------
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

-- ---------------------------------------------------------------------------
-- 2. Profiles (1-to-1 extension of auth.users)
-- ---------------------------------------------------------------------------
create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  username text not null unique
    constraint profiles_username_length check (char_length(trim(username)) between 3 and 30)
    constraint profiles_username_format check (username ~ '^[a-zA-Z0-9_-]+$'),
  avatar_url text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

drop trigger if exists trg_profiles_updated_at on public.profiles;
create trigger trg_profiles_updated_at
  before update on public.profiles
  for each row
  execute function public.set_updated_at();

-- Automatically provision a profile row whenever a new user signs up in Supabase Auth
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  base_username text;
  final_username text;
begin
  base_username := coalesce(
    nullif(trim(new.raw_user_meta_data ->> 'username'), ''),
    split_part(coalesce(new.email, 'user'), '@', 1)
  );
  -- Sanitize to allowed characters and enforce min length
  base_username := regexp_replace(base_username, '[^a-zA-Z0-9_-]', '_', 'g');
  if char_length(base_username) < 3 then
    base_username := 'user_' || substr(replace(new.id::text, '-', ''), 1, 6);
  end if;
  base_username := substr(base_username, 1, 22);

  final_username := base_username;
  if exists (select 1 from public.profiles where username = final_username) then
    final_username := base_username || '_' || substr(replace(new.id::text, '-', ''), 1, 6);
  end if;

  insert into public.profiles (id, username, avatar_url)
  values (
    new.id,
    final_username,
    nullif(trim(new.raw_user_meta_data ->> 'avatar_url'), '')
  )
  on conflict (id) do nothing;

  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row
  execute function public.handle_new_user();

-- ---------------------------------------------------------------------------
-- 3. Workspaces
-- ---------------------------------------------------------------------------
create table if not exists public.workspaces (
  id uuid primary key default gen_random_uuid(),
  name text not null
    constraint workspaces_name_length check (char_length(trim(name)) between 1 and 100),
  owner_id uuid not null references public.profiles(id) on delete cascade,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists idx_workspaces_owner_id on public.workspaces(owner_id);

drop trigger if exists trg_workspaces_updated_at on public.workspaces;
create trigger trg_workspaces_updated_at
  before update on public.workspaces
  for each row
  execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- 4. Workspace Members & Roles (owner, admin, member)
-- ---------------------------------------------------------------------------
create table if not exists public.workspace_members (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces(id) on delete cascade,
  user_id uuid not null references public.profiles(id) on delete cascade,
  role text not null
    constraint workspace_members_role_check check (role in ('owner', 'admin', 'member')),
  joined_at timestamptz not null default now(),
  constraint workspace_members_unique_member unique (workspace_id, user_id)
);

create index if not exists idx_workspace_members_workspace_id on public.workspace_members(workspace_id);
create index if not exists idx_workspace_members_user_id on public.workspace_members(user_id);

-- ---------------------------------------------------------------------------
-- 5. Workspace Invitations
-- ---------------------------------------------------------------------------
create table if not exists public.workspace_invitations (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces(id) on delete cascade,
  invited_by uuid not null references public.profiles(id) on delete cascade,
  invitee_email text not null
    constraint workspace_invitations_email_nonempty check (char_length(trim(invitee_email)) > 3),
  role text not null
    constraint workspace_invitations_role_check check (role in ('admin', 'member')),
  status text not null default 'pending'
    constraint workspace_invitations_status_check check (status in ('pending', 'accepted', 'declined', 'revoked')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists idx_workspace_invitations_workspace_id on public.workspace_invitations(workspace_id);
create index if not exists idx_workspace_invitations_email on public.workspace_invitations(lower(invitee_email));

-- Prevent duplicate pending invites to the same email for the same workspace
create unique index if not exists idx_workspace_invitations_unique_pending
  on public.workspace_invitations(workspace_id, lower(invitee_email))
  where status = 'pending';

drop trigger if exists trg_workspace_invitations_updated_at on public.workspace_invitations;
create trigger trg_workspace_invitations_updated_at
  before update on public.workspace_invitations
  for each row
  execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- 6. RLS Security Helper Functions (SECURITY DEFINER avoids policy recursion)
-- ---------------------------------------------------------------------------
create or replace function public.is_workspace_member(ws_id uuid, uid uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1
    from public.workspace_members wm
    where wm.workspace_id = ws_id
      and wm.user_id = uid
  );
$$;

create or replace function public.has_workspace_role(ws_id uuid, uid uuid, allowed_roles text[])
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1
    from public.workspace_members wm
    where wm.workspace_id = ws_id
      and wm.user_id = uid
      and wm.role = any(allowed_roles)
  );
$$;

-- ---------------------------------------------------------------------------
-- 7. Row Level Security (RLS) Policies
-- ---------------------------------------------------------------------------
alter table public.profiles enable row level security;
alter table public.workspaces enable row level security;
alter table public.workspace_members enable row level security;
alter table public.workspace_invitations enable row level security;

-- Profiles policies
drop policy if exists "Authenticated users can view profiles" on public.profiles;
create policy "Authenticated users can view profiles"
  on public.profiles for select
  using (auth.role() = 'authenticated');

drop policy if exists "Users can insert their own profile" on public.profiles;
create policy "Users can insert their own profile"
  on public.profiles for insert
  with check (auth.uid() = id);

drop policy if exists "Users can update their own profile" on public.profiles;
create policy "Users can update their own profile"
  on public.profiles for update
  using (auth.uid() = id)
  with check (auth.uid() = id);

-- Workspaces policies
drop policy if exists "Workspace members can view workspaces" on public.workspaces;
create policy "Workspace members can view workspaces"
  on public.workspaces for select
  using (public.is_workspace_member(id, auth.uid()));

drop policy if exists "Authenticated users can create workspaces" on public.workspaces;
create policy "Authenticated users can create workspaces"
  on public.workspaces for insert
  with check (auth.uid() = owner_id);

drop policy if exists "Owners and admins can update workspaces" on public.workspaces;
create policy "Owners and admins can update workspaces"
  on public.workspaces for update
  using (public.has_workspace_role(id, auth.uid(), array['owner', 'admin']))
  with check (public.has_workspace_role(id, auth.uid(), array['owner', 'admin']));

drop policy if exists "Only owners can delete workspaces" on public.workspaces;
create policy "Only owners can delete workspaces"
  on public.workspaces for delete
  using (public.has_workspace_role(id, auth.uid(), array['owner']));

-- Workspace Members policies
drop policy if exists "Members can view workspace membership" on public.workspace_members;
create policy "Members can view workspace membership"
  on public.workspace_members for select
  using (public.is_workspace_member(workspace_id, auth.uid()));

drop policy if exists "Owners and admins can add members" on public.workspace_members;
create policy "Owners and admins can add members"
  on public.workspace_members for insert
  with check (
    public.has_workspace_role(workspace_id, auth.uid(), array['owner', 'admin'])
    or (
      user_id = auth.uid()
      and role = 'owner'
      and exists (
        select 1 from public.workspaces w
        where w.id = workspace_id and w.owner_id = auth.uid()
      )
    )
  );

drop policy if exists "Only owners can change member roles" on public.workspace_members;
create policy "Only owners can change member roles"
  on public.workspace_members for update
  using (public.has_workspace_role(workspace_id, auth.uid(), array['owner']))
  with check (public.has_workspace_role(workspace_id, auth.uid(), array['owner']));

drop policy if exists "Owners, admins, or self can remove membership" on public.workspace_members;
create policy "Owners, admins, or self can remove membership"
  on public.workspace_members for delete
  using (
    public.has_workspace_role(workspace_id, auth.uid(), array['owner', 'admin'])
    or user_id = auth.uid()
  );

-- Workspace Invitations policies
drop policy if exists "Owners, admins, and invitees can view invitations" on public.workspace_invitations;
create policy "Owners, admins, and invitees can view invitations"
  on public.workspace_invitations for select
  using (
    public.has_workspace_role(workspace_id, auth.uid(), array['owner', 'admin'])
    or lower(invitee_email) = lower(coalesce(auth.jwt() ->> 'email', ''))
  );

drop policy if exists "Owners and admins can create invitations" on public.workspace_invitations;
create policy "Owners and admins can create invitations"
  on public.workspace_invitations for insert
  with check (
    invited_by = auth.uid()
    and public.has_workspace_role(workspace_id, auth.uid(), array['owner', 'admin'])
  );

drop policy if exists "Owners, admins, and invitees can update invitations" on public.workspace_invitations;
create policy "Owners, admins, and invitees can update invitations"
  on public.workspace_invitations for update
  using (
    public.has_workspace_role(workspace_id, auth.uid(), array['owner', 'admin'])
    or lower(invitee_email) = lower(coalesce(auth.jwt() ->> 'email', ''))
  );

drop policy if exists "Owners and admins can delete invitations" on public.workspace_invitations;
create policy "Owners and admins can delete invitations"
  on public.workspace_invitations for delete
  using (public.has_workspace_role(workspace_id, auth.uid(), array['owner', 'admin']));
