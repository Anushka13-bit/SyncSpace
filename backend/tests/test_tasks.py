"""Tests for workspace Kanban tasks, permissions, activity history, and WebSocket sync."""

from fastapi.testclient import TestClient

from tests.conftest import InMemoryRepository, USERS
from tests.test_workspaces import _seed_workspace_with_roles


def test_task_crud_permissions_and_activity_history(
    client: TestClient, repo: InMemoryRepository, active_user_holder: dict
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)

    # Cannot assign to an outsider
    bad_assign = client.post(
        f"/api/workspaces/{ws_id}/tasks",
        json={"title": "Bad assign", "assignee_id": USERS["outsider"].id},
    )
    assert bad_assign.status_code == 400

    # Create task assigned to member
    create_res = client.post(
        f"/api/workspaces/{ws_id}/tasks",
        json={
            "title": "Build Kanban board",
            "description": "Drag and drop across columns",
            "status": "todo",
            "priority": "urgent",
            "due_date": "2026-12-20",
            "assignee_id": USERS["member"].id,
        },
    )
    assert create_res.status_code == 201
    task = create_res.json()
    assert task["status"] == "todo"
    assert task["priority"] == "urgent"
    assert task["assignee_username"] == "member_user"

    # Member moves task to in_progress and edits description
    active_user_holder["user"] = USERS["member"]
    move_res = client.patch(
        f"/api/workspaces/{ws_id}/tasks/{task['id']}",
        json={"status": "in_progress", "description": "In progress now"},
    )
    assert move_res.status_code == 200
    assert move_res.json()["status"] == "in_progress"

    # Unassign task
    unassign_res = client.patch(
        f"/api/workspaces/{ws_id}/tasks/{task['id']}",
        json={"assignee_id": None},
    )
    assert unassign_res.status_code == 200
    assert unassign_res.json()["assignee_id"] is None

    # Activity history contains created, moved, updated, and unassigned
    activities = client.get(f"/api/workspaces/{ws_id}/tasks/{task['id']}/activities").json()
    actions = [a["action"] for a in activities]
    assert "created" in actions
    assert "moved" in actions
    assert "updated" in actions
    assert "unassigned" in actions

    # Non-creator regular member cannot delete task created by owner
    assert (
        client.delete(f"/api/workspaces/{ws_id}/tasks/{task['id']}").status_code == 403
    )

    # Outsider cannot list tasks or activities
    active_user_holder["user"] = USERS["outsider"]
    assert client.get(f"/api/workspaces/{ws_id}/tasks").status_code == 403
    assert (
        client.get(f"/api/workspaces/{ws_id}/tasks/{task['id']}/activities").status_code
        == 403
    )

    # Admin can delete task
    active_user_holder["user"] = USERS["admin"]
    assert (
        client.delete(f"/api/workspaces/{ws_id}/tasks/{task['id']}").status_code == 204
    )


def test_task_websocket_broadcasts_updates_to_members(
    client: TestClient, repo: InMemoryRepository, active_user_holder: dict
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)

    active_user_holder["user"] = USERS["member"]
    with client.websocket_connect(f"/ws/workspaces/{ws_id}/tasks?token=member") as ws:
        ready = ws.receive_json()
        assert ready["type"] == "tasks.ready"

        # Owner creates, moves, and deletes a task -> member receives live WS events
        active_user_holder["user"] = USERS["owner"]
        created = client.post(
            f"/api/workspaces/{ws_id}/tasks",
            json={"title": "Realtime task"},
        ).json()
        ev1 = ws.receive_json()
        assert ev1["type"] == "task.created"
        assert ev1["task"]["id"] == created["id"]

        client.patch(
            f"/api/workspaces/{ws_id}/tasks/{created['id']}",
            json={"status": "completed"},
        )
        ev2 = ws.receive_json()
        assert ev2["type"] == "task.updated"
        assert ev2["task"]["status"] == "completed"

        client.delete(f"/api/workspaces/{ws_id}/tasks/{created['id']}")
        ev3 = ws.receive_json()
        assert ev3["type"] == "task.deleted"
        assert ev3["task_id"] == created["id"]
