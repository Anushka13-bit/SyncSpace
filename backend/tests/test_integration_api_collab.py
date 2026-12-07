"""Automated integration tests covering health, metrics, APIs, and collab auth."""

from fastapi.testclient import TestClient

from tests.conftest import InMemoryRepository, USERS
from tests.test_workspaces import _seed_workspace_with_roles


def test_health_readiness_metrics_and_request_id(client: TestClient) -> None:
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.headers.get("X-Request-ID")

    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert ready.json()["redis"] in {"connected", "in_process_fallback", "disconnected"}

    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    body = metrics.json()
    assert body["service"] == "syncspace-backend"
    assert body["uptime_seconds"] >= 0


def test_end_to_end_workspace_document_note_chat_task_and_collab_access(
    client: TestClient, repo: InMemoryRepository, active_user_holder: dict
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)

    # Create a code document and a collaborative note
    code_doc = client.post(
        f"/api/workspaces/{ws_id}/documents",
        json={"title": "collab.ts", "language": "typescript"},
    ).json()
    note_doc = client.post(
        f"/api/workspaces/{ws_id}/notes",
        json={"title": "Runbook"},
    ).json()

    # Create a task assigned to member and post a chat message
    task = client.post(
        f"/api/workspaces/{ws_id}/tasks",
        json={"title": "Deploy to staging", "assignee_id": USERS["member"].id},
    )
    assert task.status_code == 201

    chat = client.post(
        f"/api/workspaces/{ws_id}/messages",
        json={"content": "Staging deploy ready"},
    )
    assert chat.status_code == 201

    # Member verifies collaboration access for both code document and note
    active_user_holder["user"] = USERS["member"]
    code_access = client.get(
        f"/api/documents/{code_doc['id']}/access", params={"workspace_id": ws_id}
    )
    assert code_access.status_code == 200
    assert code_access.json()["doc_type"] == "code"

    note_access = client.get(
        f"/api/documents/{note_doc['id']}/access", params={"workspace_id": ws_id}
    )
    assert note_access.status_code == 200
    assert note_access.json()["doc_type"] == "note"

    # Member received notifications for doc/note creation, task assignment, and chat
    notifs = client.get("/api/notifications").json()
    assert notifs["unread_count"] >= 3

    # Outsider is denied collaboration access
    active_user_holder["user"] = USERS["outsider"]
    assert (
        client.get(
            f"/api/documents/{code_doc['id']}/access", params={"workspace_id": ws_id}
        ).status_code
        == 403
    )
