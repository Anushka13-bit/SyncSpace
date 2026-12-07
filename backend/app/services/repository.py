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

    # Chat messages
    def get_chat_message(self, message_id: str) -> dict[str, Any] | None: ...
    def get_chat_message_by_client_id(
        self, workspace_id: str, sender_id: str, client_message_id: str
    ) -> dict[str, Any] | None: ...
    def list_chat_messages(
        self,
        workspace_id: str,
        *,
        limit: int = 50,
        after_id: str | None = None,
        before_id: str | None = None,
    ) -> list[dict[str, Any]]: ...
    def create_chat_message(
        self,
        workspace_id: str,
        sender_id: str,
        content: str,
        client_message_id: str | None = None,
    ) -> dict[str, Any]: ...

    # Documents & Notes
    def list_documents(
        self, workspace_id: str, *, doc_type: str | None = None
    ) -> list[dict[str, Any]]: ...
    def get_document(self, document_id: str) -> dict[str, Any] | None: ...
    def create_document(
        self,
        workspace_id: str,
        title: str,
        language: str,
        created_by: str,
        *,
        doc_type: str = "code",
    ) -> dict[str, Any]: ...
    def update_document(self, document_id: str, updates: dict[str, Any]) -> dict[str, Any]: ...
    def delete_document(self, document_id: str) -> None: ...

    # Tasks
    def list_tasks(self, workspace_id: str) -> list[dict[str, Any]]: ...
    def get_task(self, task_id: str) -> dict[str, Any] | None: ...
    def create_task(
        self,
        workspace_id: str,
        title: str,
        description: str,
        status: str,
        priority: str,
        due_date: str | None,
        assignee_id: str | None,
        created_by: str,
    ) -> dict[str, Any]: ...
    def update_task(self, task_id: str, updates: dict[str, Any]) -> dict[str, Any]: ...
    def delete_task(self, task_id: str) -> None: ...
    def list_task_activities(self, task_id: str) -> list[dict[str, Any]]: ...
    def create_task_activity(
        self,
        task_id: str,
        workspace_id: str,
        actor_id: str,
        action: str,
        details: dict[str, Any],
    ) -> dict[str, Any]: ...

    # Notifications
    def find_user_id_by_email(self, email: str) -> str | None: ...
    def list_notifications(
        self, recipient_id: str, *, unread_only: bool = False, limit: int = 50
    ) -> list[dict[str, Any]]: ...
    def count_unread_notifications(self, recipient_id: str) -> int: ...
    def get_notification(self, notification_id: str) -> dict[str, Any] | None: ...
    def create_notification(
        self,
        recipient_id: str,
        workspace_id: str | None,
        actor_id: str | None,
        notification_type: str,
        title: str,
        body: str,
        metadata: dict[str, Any],
    ) -> dict[str, Any]: ...
    def mark_notification_read(self, notification_id: str) -> dict[str, Any]: ...
    def mark_all_notifications_read(self, recipient_id: str) -> None: ...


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

    # --- Chat messages ---
    def _hydrate_chat_message(self, row: dict[str, Any]) -> dict[str, Any]:
        sender = row.get("sender") or {}
        return {
            "id": row["id"],
            "workspace_id": row["workspace_id"],
            "sender_id": row["sender_id"],
            "sender_name": sender.get("username") or "unknown",
            "client_message_id": row.get("client_message_id"),
            "content": row["content"],
            "created_at": row["created_at"],
        }

    def get_chat_message(self, message_id: str) -> dict[str, Any] | None:
        res = (
            self._client.table("chat_messages")
            .select("id, workspace_id, sender_id, client_message_id, content, created_at, sender:profiles(username)")
            .eq("id", message_id)
            .limit(1)
            .execute()
        )
        return self._hydrate_chat_message(res.data[0]) if res.data else None

    def get_chat_message_by_client_id(
        self, workspace_id: str, sender_id: str, client_message_id: str
    ) -> dict[str, Any] | None:
        res = (
            self._client.table("chat_messages")
            .select("id, workspace_id, sender_id, client_message_id, content, created_at, sender:profiles(username)")
            .eq("workspace_id", workspace_id)
            .eq("sender_id", sender_id)
            .eq("client_message_id", client_message_id)
            .limit(1)
            .execute()
        )
        return self._hydrate_chat_message(res.data[0]) if res.data else None

    def list_chat_messages(
        self,
        workspace_id: str,
        *,
        limit: int = 50,
        after_id: str | None = None,
        before_id: str | None = None,
    ) -> list[dict[str, Any]]:
        query = (
            self._client.table("chat_messages")
            .select("id, workspace_id, sender_id, client_message_id, content, created_at, sender:profiles(username)")
            .eq("workspace_id", workspace_id)
        )

        if after_id:
            after = self.get_chat_message(after_id)
            if after is None or after["workspace_id"] != workspace_id:
                return []
            query = query.gt("created_at", after["created_at"]).order("created_at", desc=False).limit(limit)
            rows = list(query.execute().data or [])
            return [self._hydrate_chat_message(row) for row in rows]

        if before_id:
            before = self.get_chat_message(before_id)
            if before is None or before["workspace_id"] != workspace_id:
                return []
            query = query.lt("created_at", before["created_at"])

        query = query.order("created_at", desc=True).limit(limit)
        rows = list(query.execute().data or [])
        rows.reverse()
        return [self._hydrate_chat_message(row) for row in rows]

    def create_chat_message(
        self,
        workspace_id: str,
        sender_id: str,
        content: str,
        client_message_id: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "workspace_id": workspace_id,
            "sender_id": sender_id,
            "content": content,
        }
        if client_message_id:
            payload["client_message_id"] = client_message_id

        try:
            res = self._client.table("chat_messages").insert(payload).execute()
        except Exception as exc:
            already = self._existing_on_conflict(workspace_id, sender_id, client_message_id, exc)
            if already is not None:
                return already
            raise

        created = res.data[0]
        hydrated = self.get_chat_message(created["id"])
        return hydrated if hydrated is not None else created

    def _existing_on_conflict(
        self,
        workspace_id: str,
        sender_id: str,
        client_message_id: str | None,
        exc: Exception,
    ) -> dict[str, Any] | None:
        if not client_message_id:
            return None
        code = getattr(exc, "code", None)
        message = str(exc).lower()
        if code not in {"23505", 23505} and "duplicate" not in message and "unique" not in message:
            return None
        return self.get_chat_message_by_client_id(workspace_id, sender_id, client_message_id)

    # --- Documents & Notes ---
    def _hydrate_document(self, row: dict[str, Any]) -> dict[str, Any]:
        doc = dict(row)
        doc.pop("yjs_state", None)
        creator = doc.pop("creator", None) or {}
        editor = doc.pop("editor", None) or {}
        doc.setdefault("doc_type", "code")
        doc["created_by_username"] = creator.get("username") or doc.get("created_by_username")
        doc["last_edited_by_username"] = editor.get("username") or doc.get("last_edited_by_username")
        return doc

    def list_documents(
        self, workspace_id: str, *, doc_type: str | None = None
    ) -> list[dict[str, Any]]:
        query = (
            self._client.table("documents")
            .select(
                "id, workspace_id, title, doc_type, language, created_by, last_edited_by, created_at, updated_at, "
                "creator:profiles!documents_created_by_fkey(username), "
                "editor:profiles!documents_last_edited_by_fkey(username)"
            )
            .eq("workspace_id", workspace_id)
        )
        if doc_type is not None:
            query = query.eq("doc_type", doc_type)
        res = query.order("updated_at", desc=True).execute()
        return [self._hydrate_document(row) for row in (res.data or [])]

    def get_document(self, document_id: str) -> dict[str, Any] | None:
        res = (
            self._client.table("documents")
            .select(
                "id, workspace_id, title, doc_type, language, created_by, last_edited_by, created_at, updated_at, "
                "creator:profiles!documents_created_by_fkey(username), "
                "editor:profiles!documents_last_edited_by_fkey(username)"
            )
            .eq("id", document_id)
            .limit(1)
            .execute()
        )
        return self._hydrate_document(res.data[0]) if res.data else None

    def create_document(
        self,
        workspace_id: str,
        title: str,
        language: str,
        created_by: str,
        *,
        doc_type: str = "code",
    ) -> dict[str, Any]:
        res = (
            self._client.table("documents")
            .insert(
                {
                    "workspace_id": workspace_id,
                    "title": title,
                    "doc_type": doc_type,
                    "language": language,
                    "created_by": created_by,
                    "last_edited_by": created_by,
                }
            )
            .execute()
        )
        created = res.data[0]
        hydrated = self.get_document(created["id"])
        return hydrated if hydrated is not None else self._hydrate_document(created)

    def update_document(self, document_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        self._client.table("documents").update(updates).eq("id", document_id).execute()
        hydrated = self.get_document(document_id)
        assert hydrated is not None
        return hydrated

    def delete_document(self, document_id: str) -> None:
        self._client.table("documents").delete().eq("id", document_id).execute()

    # --- Tasks ---
    def _hydrate_task(self, row: dict[str, Any]) -> dict[str, Any]:
        task = dict(row)
        assignee = task.pop("assignee", None) or {}
        task["assignee_username"] = assignee.get("username") or task.get("assignee_username")
        return task

    def list_tasks(self, workspace_id: str) -> list[dict[str, Any]]:
        res = (
            self._client.table("tasks")
            .select("*, assignee:profiles!tasks_assignee_id_fkey(username)")
            .eq("workspace_id", workspace_id)
            .order("position", desc=False)
            .order("created_at", desc=False)
            .execute()
        )
        return [self._hydrate_task(row) for row in (res.data or [])]

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        res = (
            self._client.table("tasks")
            .select("*, assignee:profiles!tasks_assignee_id_fkey(username)")
            .eq("id", task_id)
            .limit(1)
            .execute()
        )
        return self._hydrate_task(res.data[0]) if res.data else None

    def create_task(
        self,
        workspace_id: str,
        title: str,
        description: str,
        status: str,
        priority: str,
        due_date: str | None,
        assignee_id: str | None,
        created_by: str,
    ) -> dict[str, Any]:
        res = (
            self._client.table("tasks")
            .insert(
                {
                    "workspace_id": workspace_id,
                    "title": title,
                    "description": description,
                    "status": status,
                    "priority": priority,
                    "due_date": due_date,
                    "assignee_id": assignee_id,
                    "created_by": created_by,
                }
            )
            .execute()
        )
        created = res.data[0]
        hydrated = self.get_task(created["id"])
        return hydrated if hydrated is not None else self._hydrate_task(created)

    def update_task(self, task_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        self._client.table("tasks").update(updates).eq("id", task_id).execute()
        hydrated = self.get_task(task_id)
        assert hydrated is not None
        return hydrated

    def delete_task(self, task_id: str) -> None:
        self._client.table("tasks").delete().eq("id", task_id).execute()

    def _hydrate_task_activity(self, row: dict[str, Any]) -> dict[str, Any]:
        item = dict(row)
        actor = item.pop("actor", None) or {}
        item["actor_username"] = actor.get("username") or item.get("actor_username")
        return item

    def list_task_activities(self, task_id: str) -> list[dict[str, Any]]:
        res = (
            self._client.table("task_activities")
            .select("*, actor:profiles!task_activities_actor_id_fkey(username)")
            .eq("task_id", task_id)
            .order("created_at", desc=True)
            .execute()
        )
        return [self._hydrate_task_activity(row) for row in (res.data or [])]

    def create_task_activity(
        self,
        task_id: str,
        workspace_id: str,
        actor_id: str,
        action: str,
        details: dict[str, Any],
    ) -> dict[str, Any]:
        res = (
            self._client.table("task_activities")
            .insert(
                {
                    "task_id": task_id,
                    "workspace_id": workspace_id,
                    "actor_id": actor_id,
                    "action": action,
                    "details": details,
                }
            )
            .execute()
        )
        created = res.data[0]
        profile = self.get_profile(actor_id)
        created["actor_username"] = profile["username"] if profile else None
        return created

    # --- Notifications ---
    def _hydrate_notification(self, row: dict[str, Any]) -> dict[str, Any]:
        item = dict(row)
        actor = item.pop("actor", None) or {}
        item["actor_username"] = actor.get("username") or item.get("actor_username")
        return item

    def find_user_id_by_email(self, email: str) -> str | None:
        res = self._client.rpc(
            "find_profile_id_by_email", {"target_email": email.strip().lower()}
        ).execute()
        if isinstance(res.data, str) and res.data:
            return res.data
        return None

    def list_notifications(
        self, recipient_id: str, *, unread_only: bool = False, limit: int = 50
    ) -> list[dict[str, Any]]:
        query = (
            self._client.table("notifications")
            .select("*, actor:profiles!notifications_actor_id_fkey(username)")
            .eq("recipient_id", recipient_id)
        )
        if unread_only:
            query = query.eq("is_read", False)
        res = query.order("created_at", desc=True).limit(limit).execute()
        return [self._hydrate_notification(row) for row in (res.data or [])]

    def count_unread_notifications(self, recipient_id: str) -> int:
        res = (
            self._client.table("notifications")
            .select("id", count="exact")
            .eq("recipient_id", recipient_id)
            .eq("is_read", False)
            .execute()
        )
        if getattr(res, "count", None) is not None:
            return int(res.count)
        return len(res.data or [])

    def get_notification(self, notification_id: str) -> dict[str, Any] | None:
        res = (
            self._client.table("notifications")
            .select("*, actor:profiles!notifications_actor_id_fkey(username)")
            .eq("id", notification_id)
            .limit(1)
            .execute()
        )
        return self._hydrate_notification(res.data[0]) if res.data else None

    def create_notification(
        self,
        recipient_id: str,
        workspace_id: str | None,
        actor_id: str | None,
        notification_type: str,
        title: str,
        body: str,
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        res = (
            self._client.table("notifications")
            .insert(
                {
                    "recipient_id": recipient_id,
                    "workspace_id": workspace_id,
                    "actor_id": actor_id,
                    "type": notification_type,
                    "title": title,
                    "body": body,
                    "metadata": metadata,
                    "is_read": False,
                }
            )
            .execute()
        )
        created = res.data[0]
        hydrated = self.get_notification(created["id"])
        return hydrated if hydrated is not None else self._hydrate_notification(created)

    def mark_notification_read(self, notification_id: str) -> dict[str, Any]:
        from datetime import datetime, timezone

        (
            self._client.table("notifications")
            .update({"is_read": True, "read_at": datetime.now(timezone.utc).isoformat()})
            .eq("id", notification_id)
            .execute()
        )
        hydrated = self.get_notification(notification_id)
        assert hydrated is not None
        return hydrated

    def mark_all_notifications_read(self, recipient_id: str) -> None:
        from datetime import datetime, timezone

        (
            self._client.table("notifications")
            .update({"is_read": True, "read_at": datetime.now(timezone.utc).isoformat()})
            .eq("recipient_id", recipient_id)
            .eq("is_read", False)
            .execute()
        )
