"""Domain service for workspace tasks and assignment notifications."""

from typing import Any

from fastapi import HTTPException, status

from app.core.supabase import AuthenticatedUser
from app.schemas.task import (
    TaskActivityResponse,
    TaskCreateRequest,
    TaskResponse,
    TaskUpdateRequest,
)
from app.services.notification_service import NotificationService
from app.services.profile_service import ProfileService
from app.services.repository import DataRepository
from app.services.workspace_service import WorkspaceService


class TaskService:
    """Manages workspace tasks, member assignments, and assignment notifications."""

    def __init__(
        self,
        repo: DataRepository,
        notifications: NotificationService | None = None,
    ) -> None:
        self._repo = repo
        self._workspaces = WorkspaceService(repo)
        self._profiles = ProfileService(repo)
        self._notifications = notifications

    def _get_task_or_404(self, task_id: str, workspace_id: str) -> dict[str, Any]:
        task = self._repo.get_task(task_id)
        if task is None or str(task["workspace_id"]) != workspace_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found.",
            )
        return task

    def _validate_assignee(self, workspace_id: str, assignee_id: str | None) -> None:
        if assignee_id is None:
            return
        if self._repo.get_member(workspace_id, assignee_id) is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Assignee must be a member of this workspace.",
            )

    def list_tasks(
        self, workspace_id: str, user: AuthenticatedUser
    ) -> list[TaskResponse]:
        self._workspaces._require_member(workspace_id, user.id)
        return [TaskResponse(**row) for row in self._repo.list_tasks(workspace_id)]

    async def create_task(
        self,
        workspace_id: str,
        user: AuthenticatedUser,
        payload: TaskCreateRequest,
    ) -> TaskResponse:
        workspace, _ = self._workspaces._require_member(workspace_id, user.id)
        profile = self._profiles.get_or_create_profile(user)
        assignee_id = str(payload.assignee_id) if payload.assignee_id else None
        self._validate_assignee(workspace_id, assignee_id)

        created = self._repo.create_task(
            workspace_id=workspace_id,
            title=payload.title,
            description=payload.description,
            status=payload.status,
            priority=payload.priority,
            due_date=payload.due_date.isoformat() if payload.due_date else None,
            assignee_id=assignee_id,
            created_by=user.id,
        )
        task = TaskResponse(**created)
        self._repo.create_task_activity(
            task_id=str(task.id),
            workspace_id=workspace_id,
            actor_id=user.id,
            action="created",
            details={"status": task.status, "priority": task.priority},
        )

        if assignee_id and self._notifications is not None:
            await self._notifications.notify_user(
                recipient_id=assignee_id,
                notification_type="task_assigned",
                title=f"Assigned task: {task.title}",
                body=f"{profile.username} assigned you a task in {workspace['name']}.",
                workspace_id=workspace_id,
                actor_id=user.id,
                metadata={
                    "task_id": str(task.id),
                    "workspace_id": workspace_id,
                    "path": f"/workspaces/{workspace_id}",
                },
            )
        return task

    async def update_task(
        self,
        workspace_id: str,
        task_id: str,
        user: AuthenticatedUser,
        payload: TaskUpdateRequest,
    ) -> TaskResponse:
        workspace, _ = self._workspaces._require_member(workspace_id, user.id)
        existing = self._get_task_or_404(task_id, workspace_id)
        profile = self._profiles.get_or_create_profile(user)

        updates: dict[str, Any] = {}
        if payload.title is not None:
            updates["title"] = payload.title
        if payload.description is not None:
            updates["description"] = payload.description
        if payload.status is not None:
            updates["status"] = payload.status
        if payload.priority is not None:
            updates["priority"] = payload.priority
        if payload.position is not None:
            updates["position"] = payload.position
        if "due_date" in payload.model_fields_set:
            updates["due_date"] = payload.due_date.isoformat() if payload.due_date else None

        new_assignee_id: str | None = existing.get("assignee_id")
        assignee_changed = False
        if "assignee_id" in payload.model_fields_set:
            new_assignee_id = str(payload.assignee_id) if payload.assignee_id else None
            self._validate_assignee(workspace_id, new_assignee_id)
            updates["assignee_id"] = new_assignee_id
            assignee_changed = new_assignee_id != existing.get("assignee_id")

        if not updates:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No task fields provided to update.",
            )

        updated = self._repo.update_task(task_id, updates)
        task = TaskResponse(**updated)

        if payload.status is not None and payload.status != existing.get("status"):
            self._repo.create_task_activity(
                task_id=task_id,
                workspace_id=workspace_id,
                actor_id=user.id,
                action="moved",
                details={
                    "from_status": existing.get("status"),
                    "to_status": payload.status,
                },
            )

        if assignee_changed:
            if new_assignee_id:
                self._repo.create_task_activity(
                    task_id=task_id,
                    workspace_id=workspace_id,
                    actor_id=user.id,
                    action="assigned",
                    details={
                        "assignee_id": new_assignee_id,
                        "assignee_username": task.assignee_username,
                    },
                )
            else:
                self._repo.create_task_activity(
                    task_id=task_id,
                    workspace_id=workspace_id,
                    actor_id=user.id,
                    action="unassigned",
                    details={"previous_assignee_id": existing.get("assignee_id")},
                )

        other_fields = [
            f
            for f in updates
            if f not in {"status", "assignee_id", "position"}
        ]
        if other_fields:
            self._repo.create_task_activity(
                task_id=task_id,
                workspace_id=workspace_id,
                actor_id=user.id,
                action="updated",
                details={"changed_fields": other_fields},
            )

        if assignee_changed and new_assignee_id and self._notifications is not None:
            await self._notifications.notify_user(
                recipient_id=new_assignee_id,
                notification_type="task_assigned",
                title=f"Assigned task: {task.title}",
                body=f"{profile.username} assigned you a task in {workspace['name']}.",
                workspace_id=workspace_id,
                actor_id=user.id,
                metadata={
                    "task_id": str(task.id),
                    "workspace_id": workspace_id,
                    "path": f"/workspaces/{workspace_id}",
                },
            )
        return task

    def delete_task(
        self, workspace_id: str, task_id: str, user: AuthenticatedUser
    ) -> None:
        _, member = self._workspaces._require_member(workspace_id, user.id)
        task = self._get_task_or_404(task_id, workspace_id)
        if task["created_by"] != user.id and member["role"] not in {"owner", "admin"}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only task creators, workspace owners, or admins can delete tasks.",
            )
        self._repo.delete_task(task_id)

    def list_activities(
        self, workspace_id: str, task_id: str, user: AuthenticatedUser
    ) -> list[TaskActivityResponse]:
        self._workspaces._require_member(workspace_id, user.id)
        self._get_task_or_404(task_id, workspace_id)
        return [
            TaskActivityResponse(**row)
            for row in self._repo.list_task_activities(task_id)
        ]
