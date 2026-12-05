"""Repository abstraction over Supabase PostgREST for clean testability."""

from typing import Any, Protocol
from supabase import Client


class DataRepository(Protocol):
    """Persistence contract for profiles, workspaces, members, and invitations."""

    # Profiles
    def get_profile(self, user_id: str) -> dict[str, Any] | None: ...
    def get_profile_by_username(self, username: str) -> dict[str, Any] | None: ...
    def create_profile(self, user_id: str, username: str, avatar_url: str | None = None) -> dict[str, Any]: ...
    def update_profile(self, user_id: str, updates: dict[str, Any]) -> dict[str, Any]: ...

    # Workspaces
    def list_workspaces_for_user(self, user_id: str) -> list[dict[str, Any]]: ...
    def get_workspace(self, workspace_id: str) -> dict[str, Any] | None: ...
    def create_workspace(self, name: str, owner_id: str) -> dict[str, Any]: ...
    def update_workspace(self, workspace_id: str, updates: dict[str, Any]) -> dict[str, Any]: ...
    def delete_workspace(self, workspace_id: str) -> None: ...

    # Workspace members
    def get_member(self, workspace_id: str, user_id: str) -> dict[str, Any] | None: ...
    def list_members(self, workspace_id: str) -> list[dict[str, Any]]: ...
    def add_member(self, workspace_id: str, user_id: str, role: str) -> dict[str, Any]: ...
    def update_member_role(self, workspace_id: str, user_id: str, role: str) -> dict[str, Any]: ...
    def remove_member(self, workspace_id: str, user_id: str) -> None: ...

    # Invitations
    def get_invitation(self, invitation_id: str) -> dict[str, Any] | None: ...
    def find_pending_invitation(self, workspace_id: str, email: str) -> dict[str, Any] | None: ...
    def list_workspace_invitations(self, workspace_id: str) -> list[dict[str, Any]]: ...
    def list_invitations_for_email(self, email: str) -> list[dict[str, Any]]: ...
    def create_invitation(
        self, workspace_id: str, invited_by: str, invitee_email: str, role: str
    ) -> dict[str, Any]: ...
    def update_invitation_status(self, invitation_id: str, status: str) -> dict[str, Any]: ...


class SupabaseRepository:
    """Supabase PostgREST implementation of DataRepository using service-role access."""

    def __init__(self, client: Client) -> None:
        self._client = client

    # --- Profiles ---
    def get_profile(self, user_id: str) -> dict[str, Any] | None:
        res = self._client.table("profiles").select("*").eq("id", user_id).limit(1).execute()
        return res.data[0] if res.data else None

    def get_profile_by_username(self, username: str) -> dict[str, Any] | None:
        res = self._client.table("profiles").select("*").eq("username", username).limit(1).execute()
        return res.data[0] if res.data else None

    def create_profile(self, user_id: str, username: str, avatar_url: str | None = None) -> dict[str, Any]:
        res = (
            self._client.table("profiles")
            .insert({"id": user_id, "username": username, "avatar_url": avatar_url})
            .execute()
        )
        return res.data[0]

    def update_profile(self, user_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        res = self._client.table("profiles").update(updates).eq("id", user_id).execute()
        return res.data[0]

    # --- Workspaces ---
    def list_workspaces_for_user(self, user_id: str) -> list[dict[str, Any]]:
        res = (
            self._client.table("workspace_members")
            .select("role, workspace:workspaces(id, name, owner_id, created_at, updated_at)")
            .eq("user_id", user_id)
            .execute()
        )
        items: list[dict[str, Any]] = []
        for row in res.data or []:
            workspace = row.get("workspace")
            if workspace:
                items.append({**workspace, "role": row["role"]})
        return items

    def get_workspace(self, workspace_id: str) -> dict[str, Any] | None:
        res = self._client.table("workspaces").select("*").eq("id", workspace_id).limit(1).execute()
        return res.data[0] if res.data else None

    def create_workspace(self, name: str, owner_id: str) -> dict[str, Any]:
        res = self._client.table("workspaces").insert({"name": name, "owner_id": owner_id}).execute()
        return res.data[0]

    def update_workspace(self, workspace_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        res = self._client.table("workspaces").update(updates).eq("id", workspace_id).execute()
        return res.data[0]

    def delete_workspace(self, workspace_id: str) -> None:
        self._client.table("workspaces").delete().eq("id", workspace_id).execute()

    # --- Workspace members ---
    def get_member(self, workspace_id: str, user_id: str) -> dict[str, Any] | None:
        res = (
            self._client.table("workspace_members")
            .select("*")
            .eq("workspace_id", workspace_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None

    def list_members(self, workspace_id: str) -> list[dict[str, Any]]:
        res = (
            self._client.table("workspace_members")
            .select("id, workspace_id, user_id, role, joined_at, profile:profiles(username, avatar_url)")
            .eq("workspace_id", workspace_id)
            .execute()
        )
        members: list[dict[str, Any]] = []
        for row in res.data or []:
            profile = row.get("profile") or {}
            members.append(
                {
                    "id": row["id"],
                    "workspace_id": row["workspace_id"],
                    "user_id": row["user_id"],
                    "role": row["role"],
                    "joined_at": row["joined_at"],
                    "username": profile.get("username", "unknown"),
                    "avatar_url": profile.get("avatar_url"),
                }
            )
        return members

    def add_member(self, workspace_id: str, user_id: str, role: str) -> dict[str, Any]:
        res = (
            self._client.table("workspace_members")
            .insert({"workspace_id": workspace_id, "user_id": user_id, "role": role})
            .execute()
        )
        return res.data[0]

    def update_member_role(self, workspace_id: str, user_id: str, role: str) -> dict[str, Any]:
        res = (
            self._client.table("workspace_members")
            .update({"role": role})
            .eq("workspace_id", workspace_id)
            .eq("user_id", user_id)
            .execute()
        )
        return res.data[0]

    def remove_member(self, workspace_id: str, user_id: str) -> None:
        (
            self._client.table("workspace_members")
            .delete()
            .eq("workspace_id", workspace_id)
            .eq("user_id", user_id)
            .execute()
        )

    # --- Invitations ---
    def get_invitation(self, invitation_id: str) -> dict[str, Any] | None:
        res = (
            self._client.table("workspace_invitations")
            .select("*, workspace:workspaces(name)")
            .eq("id", invitation_id)
            .limit(1)
            .execute()
        )
        if not res.data:
            return None
        row = res.data[0]
        workspace = row.pop("workspace", None) or {}
        row["workspace_name"] = workspace.get("name")
        return row

    def find_pending_invitation(self, workspace_id: str, email: str) -> dict[str, Any] | None:
        res = (
            self._client.table("workspace_invitations")
            .select("*")
            .eq("workspace_id", workspace_id)
            .eq("status", "pending")
            .ilike("invitee_email", email)
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None

    def list_workspace_invitations(self, workspace_id: str) -> list[dict[str, Any]]:
        res = (
            self._client.table("workspace_invitations")
            .select("*")
            .eq("workspace_id", workspace_id)
            .order("created_at", desc=True)
            .execute()
        )
        return list(res.data or [])

    def list_invitations_for_email(self, email: str) -> list[dict[str, Any]]:
        res = (
            self._client.table("workspace_invitations")
            .select("*, workspace:workspaces(name)")
            .ilike("invitee_email", email)
            .eq("status", "pending")
            .order("created_at", desc=True)
            .execute()
        )
        items: list[dict[str, Any]] = []
        for row in res.data or []:
            workspace = row.pop("workspace", None) or {}
            row["workspace_name"] = workspace.get("name")
            items.append(row)
        return items

    def create_invitation(
        self, workspace_id: str, invited_by: str, invitee_email: str, role: str
    ) -> dict[str, Any]:
        res = (
            self._client.table("workspace_invitations")
            .insert(
                {
                    "workspace_id": workspace_id,
                    "invited_by": invited_by,
                    "invitee_email": invitee_email.lower(),
                    "role": role,
                    "status": "pending",
                }
            )
            .execute()
        )
        return res.data[0]

    def update_invitation_status(self, invitation_id: str, status: str) -> dict[str, Any]:
        res = (
            self._client.table("workspace_invitations")
            .update({"status": status})
            .eq("id", invitation_id)
            .execute()
        )
        return res.data[0]
