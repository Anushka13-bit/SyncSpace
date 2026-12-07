"""Shared pytest fixtures and in-memory repository for SyncSpace API tests."""

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_repository
from app.api.ws_chat import get_ws_user
from app.core.supabase import AuthenticatedUser, get_current_user
from app.main import create_app


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class InMemoryRepository:
    """In-memory implementation of DataRepository for deterministic API tests."""

    def __init__(self) -> None:
        self.profiles: dict[str, dict[str, Any]] = {}
        self.workspaces: dict[str, dict[str, Any]] = {}
        self.members: list[dict[str, Any]] = []
        self.invitations: dict[str, dict[str, Any]] = {}
        self.chat_messages: dict[str, dict[str, Any]] = {}
        self.documents: dict[str, dict[str, Any]] = {}
        self.tasks: dict[str, dict[str, Any]] = {}
        self.task_activities: list[dict[str, Any]] = []
        self.notifications: dict[str, dict[str, Any]] = {}

    # --- Profiles ---
    def get_profile(self, user_id: str) -> dict[str, Any] | None:
        row = self.profiles.get(user_id)
        return dict(row) if row else None

    def get_profile_by_username(self, username: str) -> dict[str, Any] | None:
        for row in self.profiles.values():
            if row["username"] == username:
                return dict(row)
        return None

    def create_profile(
        self, user_id: str, username: str, avatar_url: str | None = None
    ) -> dict[str, Any]:
        now = _now_iso()
        row = {
            "id": user_id,
            "username": username,
            "avatar_url": avatar_url,
            "created_at": now,
            "updated_at": now,
        }
        self.profiles[user_id] = row
        return dict(row)

    def update_profile(self, user_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        row = self.profiles[user_id]
        row.update(updates)
        row["updated_at"] = _now_iso()
        return dict(row)

    # --- Workspaces ---
    def list_workspaces_for_user(self, user_id: str) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for member in self.members:
            if member["user_id"] == user_id:
                ws = self.workspaces.get(member["workspace_id"])
                if ws:
                    results.append({**ws, "role": member["role"]})
        return results

    def get_workspace(self, workspace_id: str) -> dict[str, Any] | None:
        ws = self.workspaces.get(workspace_id)
        return dict(ws) if ws else None

    def create_workspace(self, name: str, owner_id: str) -> dict[str, Any]:
        ws_id = str(uuid4())
        now = _now_iso()
        ws = {
            "id": ws_id,
            "name": name,
            "owner_id": owner_id,
            "created_at": now,
            "updated_at": now,
        }
        self.workspaces[ws_id] = ws
        return dict(ws)

    def update_workspace(self, workspace_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        ws = self.workspaces[workspace_id]
        ws.update(updates)
        ws["updated_at"] = _now_iso()
        return dict(ws)

    def delete_workspace(self, workspace_id: str) -> None:
        self.workspaces.pop(workspace_id, None)
        self.members = [m for m in self.members if m["workspace_id"] != workspace_id]
        for inv_id in [
            iid for iid, inv in self.invitations.items() if inv["workspace_id"] == workspace_id
        ]:
            self.invitations.pop(inv_id, None)
        self.chat_messages = {
            mid: row
            for mid, row in self.chat_messages.items()
            if row["workspace_id"] != workspace_id
        }

    # --- Workspace members ---
    def get_member(self, workspace_id: str, user_id: str) -> dict[str, Any] | None:
        for member in self.members:
            if member["workspace_id"] == workspace_id and member["user_id"] == user_id:
                return dict(member)
        return None

    def list_members(self, workspace_id: str) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for member in self.members:
            if member["workspace_id"] == workspace_id:
                profile = self.profiles.get(member["user_id"], {})
                results.append(
                    {
                        **member,
                        "username": profile.get("username", "unknown"),
                        "avatar_url": profile.get("avatar_url"),
                    }
                )
        return results

    def add_member(self, workspace_id: str, user_id: str, role: str) -> dict[str, Any]:
        row = {
            "id": str(uuid4()),
            "workspace_id": workspace_id,
            "user_id": user_id,
            "role": role,
            "joined_at": _now_iso(),
        }
        self.members.append(row)
        return dict(row)

    def update_member_role(self, workspace_id: str, user_id: str, role: str) -> dict[str, Any]:
        for member in self.members:
            if member["workspace_id"] == workspace_id and member["user_id"] == user_id:
                member["role"] = role
                return dict(member)
        raise KeyError("Member not found")

    def remove_member(self, workspace_id: str, user_id: str) -> None:
        self.members = [
            m
            for m in self.members
            if not (m["workspace_id"] == workspace_id and m["user_id"] == user_id)
        ]

    # --- Invitations ---
    def get_invitation(self, invitation_id: str) -> dict[str, Any] | None:
        inv = self.invitations.get(invitation_id)
        if not inv:
            return None
        ws = self.workspaces.get(inv["workspace_id"], {})
        return {**inv, "workspace_name": ws.get("name")}

    def find_pending_invitation(self, workspace_id: str, email: str) -> dict[str, Any] | None:
        target = email.lower()
        for inv in self.invitations.values():
            if (
                inv["workspace_id"] == workspace_id
                and inv["status"] == "pending"
                and inv["invitee_email"].lower() == target
            ):
                return dict(inv)
        return None

    def list_workspace_invitations(self, workspace_id: str) -> list[dict[str, Any]]:
        return [
            dict(inv)
            for inv in self.invitations.values()
            if inv["workspace_id"] == workspace_id
        ]

    def list_invitations_for_email(self, email: str) -> list[dict[str, Any]]:
        target = email.lower()
        results: list[dict[str, Any]] = []
        for inv in self.invitations.values():
            if inv["invitee_email"].lower() == target and inv["status"] == "pending":
                ws = self.workspaces.get(inv["workspace_id"], {})
                results.append({**inv, "workspace_name": ws.get("name")})
        return results

    def create_invitation(
        self, workspace_id: str, invited_by: str, invitee_email: str, role: str
    ) -> dict[str, Any]:
        inv_id = str(uuid4())
        now = _now_iso()
        inv = {
            "id": inv_id,
            "workspace_id": workspace_id,
            "invited_by": invited_by,
            "invitee_email": invitee_email.lower(),
            "role": role,
            "status": "pending",
            "created_at": now,
            "updated_at": now,
        }
        self.invitations[inv_id] = inv
        ws = self.workspaces.get(workspace_id, {})
        return {**inv, "workspace_name": ws.get("name")}

    def update_invitation_status(self, invitation_id: str, status: str) -> dict[str, Any]:
        inv = self.invitations[invitation_id]
        inv["status"] = status
        inv["updated_at"] = _now_iso()
        ws = self.workspaces.get(inv["workspace_id"], {})
        return {**inv, "workspace_name": ws.get("name")}

    # --- Chat messages ---
    def _hydrate_chat_message(self, row: dict[str, Any]) -> dict[str, Any]:
        profile = self.profiles.get(row["sender_id"], {})
        return {
            **row,
            "sender_name": profile.get("username", "unknown"),
        }

    def get_chat_message(self, message_id: str) -> dict[str, Any] | None:
        row = self.chat_messages.get(message_id)
        return self._hydrate_chat_message(row) if row else None

    def get_chat_message_by_client_id(
        self, workspace_id: str, sender_id: str, client_message_id: str
    ) -> dict[str, Any] | None:
        for row in self.chat_messages.values():
            if (
                row["workspace_id"] == workspace_id
                and row["sender_id"] == sender_id
                and row.get("client_message_id") == client_message_id
            ):
                return self._hydrate_chat_message(row)
        return None

    def list_chat_messages(
        self,
        workspace_id: str,
        *,
        limit: int = 50,
        after_id: str | None = None,
        before_id: str | None = None,
    ) -> list[dict[str, Any]]:
        rows = [
            self._hydrate_chat_message(row)
            for row in self.chat_messages.values()
            if row["workspace_id"] == workspace_id
        ]
        rows.sort(key=lambda item: (item["created_at"], item["id"]))

        if after_id:
            after = self.get_chat_message(after_id)
            if after is None or after["workspace_id"] != workspace_id:
                return []
            rows = [
                row
                for row in rows
                if (row["created_at"], row["id"]) > (after["created_at"], after["id"])
            ]
            return rows[:limit]

        if before_id:
            before = self.get_chat_message(before_id)
            if before is None or before["workspace_id"] != workspace_id:
                return []
            rows = [
                row
                for row in rows
                if (row["created_at"], row["id"]) < (before["created_at"], before["id"])
            ]

        return rows[-limit:]

    def create_chat_message(
        self,
        workspace_id: str,
        sender_id: str,
        content: str,
        client_message_id: str | None = None,
    ) -> dict[str, Any]:
        if client_message_id:
            existing = self.get_chat_message_by_client_id(
                workspace_id, sender_id, client_message_id
            )
            if existing is not None:
                return existing
        message_id = str(uuid4())
        row = {
            "id": message_id,
            "workspace_id": workspace_id,
            "sender_id": sender_id,
            "client_message_id": client_message_id,
            "content": content,
            "created_at": _now_iso(),
        }
        self.chat_messages[message_id] = row
        return self._hydrate_chat_message(row)

    # --- Documents & Notes ---
    def _hydrate_document(self, row: dict[str, Any]) -> dict[str, Any]:
        creator = self.profiles.get(row["created_by"], {})
        editor = self.profiles.get(row.get("last_edited_by") or "", {})
        return {
            **row,
            "created_by_username": creator.get("username"),
            "last_edited_by_username": editor.get("username"),
        }

    def list_documents(
        self, workspace_id: str, *, doc_type: str | None = None
    ) -> list[dict[str, Any]]:
        rows = [
            self._hydrate_document(doc)
            for doc in self.documents.values()
            if doc["workspace_id"] == workspace_id
            and (doc_type is None or doc.get("doc_type", "code") == doc_type)
        ]
        rows.sort(key=lambda d: d["updated_at"], reverse=True)
        return rows

    def get_document(self, document_id: str) -> dict[str, Any] | None:
        doc = self.documents.get(document_id)
        return self._hydrate_document(doc) if doc else None

    def create_document(
        self,
        workspace_id: str,
        title: str,
        language: str,
        created_by: str,
        *,
        doc_type: str = "code",
    ) -> dict[str, Any]:
        doc_id = str(uuid4())
        now = _now_iso()
        doc = {
            "id": doc_id,
            "workspace_id": workspace_id,
            "title": title,
            "doc_type": doc_type,
            "language": language,
            "created_by": created_by,
            "last_edited_by": created_by,
            "created_at": now,
            "updated_at": now,
        }
        self.documents[doc_id] = doc
        return self._hydrate_document(doc)

    def update_document(self, document_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        doc = self.documents[document_id]
        doc.update(updates)
        doc["updated_at"] = _now_iso()
        return self._hydrate_document(doc)

    def delete_document(self, document_id: str) -> None:
        self.documents.pop(document_id, None)

    # --- Tasks ---
    def _hydrate_task(self, row: dict[str, Any]) -> dict[str, Any]:
        assignee = self.profiles.get(row.get("assignee_id") or "", {})
        return {**row, "assignee_username": assignee.get("username")}

    def list_tasks(self, workspace_id: str) -> list[dict[str, Any]]:
        rows = [
            self._hydrate_task(t)
            for t in self.tasks.values()
            if t["workspace_id"] == workspace_id
        ]
        rows.sort(key=lambda t: (t["position"], t["created_at"]))
        return rows

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        task = self.tasks.get(task_id)
        return self._hydrate_task(task) if task else None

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
        task_id = str(uuid4())
        now = _now_iso()
        row = {
            "id": task_id,
            "workspace_id": workspace_id,
            "title": title,
            "description": description,
            "status": status,
            "priority": priority,
            "position": 0,
            "due_date": due_date,
            "assignee_id": assignee_id,
            "created_by": created_by,
            "created_at": now,
            "updated_at": now,
        }
        self.tasks[task_id] = row
        return self._hydrate_task(row)

    def update_task(self, task_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        row = self.tasks[task_id]
        row.update(updates)
        row["updated_at"] = _now_iso()
        return self._hydrate_task(row)

    def delete_task(self, task_id: str) -> None:
        self.tasks.pop(task_id, None)
        self.task_activities = [a for a in self.task_activities if a["task_id"] != task_id]

    def list_task_activities(self, task_id: str) -> list[dict[str, Any]]:
        rows = [
            {
                **a,
                "actor_username": self.profiles.get(a["actor_id"], {}).get("username"),
            }
            for a in self.task_activities
            if a["task_id"] == task_id
        ]
        rows.sort(key=lambda a: a["created_at"], reverse=True)
        return rows

    def create_task_activity(
        self,
        task_id: str,
        workspace_id: str,
        actor_id: str,
        action: str,
        details: dict[str, Any],
    ) -> dict[str, Any]:
        row = {
            "id": str(uuid4()),
            "task_id": task_id,
            "workspace_id": workspace_id,
            "actor_id": actor_id,
            "action": action,
            "details": details,
            "created_at": _now_iso(),
        }
        self.task_activities.append(row)
        return {
            **row,
            "actor_username": self.profiles.get(actor_id, {}).get("username"),
        }

    # --- Notifications ---
    def _hydrate_notification(self, row: dict[str, Any]) -> dict[str, Any]:
        actor = self.profiles.get(row.get("actor_id") or "", {})
        return {**row, "actor_username": actor.get("username")}

    def find_user_id_by_email(self, email: str) -> str | None:
        target = email.strip().lower()
        for user in USERS.values():
            if user.email.lower() == target:
                return user.id
        return None

    def list_notifications(
        self, recipient_id: str, *, unread_only: bool = False, limit: int = 50
    ) -> list[dict[str, Any]]:
        rows = [
            self._hydrate_notification(n)
            for n in self.notifications.values()
            if n["recipient_id"] == recipient_id and (not unread_only or not n["is_read"])
        ]
        rows.sort(key=lambda n: n["created_at"], reverse=True)
        return rows[:limit]

    def count_unread_notifications(self, recipient_id: str) -> int:
        return sum(
            1
            for n in self.notifications.values()
            if n["recipient_id"] == recipient_id and not n["is_read"]
        )

    def get_notification(self, notification_id: str) -> dict[str, Any] | None:
        row = self.notifications.get(notification_id)
        return self._hydrate_notification(row) if row else None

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
        notif_id = str(uuid4())
        row = {
            "id": notif_id,
            "recipient_id": recipient_id,
            "workspace_id": workspace_id,
            "actor_id": actor_id,
            "type": notification_type,
            "title": title,
            "body": body,
            "metadata": metadata,
            "is_read": False,
            "read_at": None,
            "created_at": _now_iso(),
        }
        self.notifications[notif_id] = row
        return self._hydrate_notification(row)

    def mark_notification_read(self, notification_id: str) -> dict[str, Any]:
        row = self.notifications[notification_id]
        row["is_read"] = True
        row["read_at"] = _now_iso()
        return self._hydrate_notification(row)

    def mark_all_notifications_read(self, recipient_id: str) -> None:
        now = _now_iso()
        for row in self.notifications.values():
            if row["recipient_id"] == recipient_id and not row["is_read"]:
                row["is_read"] = True
                row["read_at"] = now


USERS = {
    "owner": AuthenticatedUser(id="11111111-1111-1111-1111-111111111111", email="owner@syncspace.dev"),
    "admin": AuthenticatedUser(id="22222222-2222-2222-2222-222222222222", email="admin@syncspace.dev"),
    "member": AuthenticatedUser(id="33333333-3333-3333-3333-333333333333", email="member@syncspace.dev"),
    "outsider": AuthenticatedUser(id="44444444-4444-4444-4444-444444444444", email="outsider@syncspace.dev"),
}


@pytest.fixture
def repo() -> InMemoryRepository:
    return InMemoryRepository()


@pytest.fixture
def active_user_holder() -> dict[str, AuthenticatedUser | None]:
    return {"user": USERS["owner"]}


@pytest.fixture
def client(
    repo: InMemoryRepository,
    active_user_holder: dict[str, AuthenticatedUser | None],
) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_repository] = lambda: repo

    def override_current_user() -> AuthenticatedUser:
        user = active_user_holder["user"]
        if user is None:
            from fastapi import HTTPException, status

            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing authentication credentials.",
            )
        return user

    app.dependency_overrides[get_current_user] = override_current_user
    app.dependency_overrides[get_ws_user] = override_current_user
    with TestClient(app) as test_client:
        yield test_client
