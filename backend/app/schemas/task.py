"""Pydantic schemas for workspace tasks and assignments."""

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

TaskStatus = Literal["todo", "in_progress", "completed"]
TaskPriority = Literal["low", "medium", "high", "urgent"]
TaskActivityAction = Literal["created", "updated", "moved", "assigned", "unassigned"]


def _validate_task_title(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Task title cannot be empty.")
    if len(cleaned) > 160:
        raise ValueError("Task title must be 160 characters or fewer.")
    return cleaned


class TaskCreateRequest(BaseModel):
    """Payload for creating a workspace task."""

    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=4000)
    status: TaskStatus = "todo"
    priority: TaskPriority = "medium"
    due_date: date | None = None
    assignee_id: UUID | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        return _validate_task_title(value)


class TaskUpdateRequest(BaseModel):
    """Payload for updating or reassigning a workspace task."""

    title: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    position: int | None = Field(default=None, ge=0)
    due_date: date | None = None
    assignee_id: UUID | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_task_title(value)


class TaskResponse(BaseModel):
    """Workspace task representation."""

    id: UUID
    workspace_id: UUID
    title: str
    description: str = ""
    status: TaskStatus
    priority: TaskPriority
    position: int = 0
    due_date: date | None = None
    assignee_id: UUID | None = None
    assignee_username: str | None = None
    created_by: UUID
    created_at: datetime
    updated_at: datetime


class TaskActivityResponse(BaseModel):
    """Audit trail entry for a workspace task."""

    id: UUID
    task_id: UUID
    workspace_id: UUID
    actor_id: UUID
    actor_username: str | None = None
    action: TaskActivityAction
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
