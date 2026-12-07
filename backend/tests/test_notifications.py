"""Tests for persistent notifications, real-time delivery, offline catch-up, and triggers."""

import asyncio
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketState

from app.core.pubsub import InProcessBus
from app.services.notification_hub import NotificationHub
from tests.conftest import InMemoryRepository, USERS
from tests.test_workspaces import _seed_workspace_with_roles


class DummyNotificationSocket:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.client_state = WebSocketState.CONNECTED

    async def send_json(self, data: dict[str, Any]) -> None:
        self.sent.append(data)


async def test_notification_hub_reaches_user_on_different_instance() -> None:
    bus = InProcessBus()
    await bus.connect()
    hub_a = NotificationHub(bus)
    hub_b = NotificationHub(bus)
    await hub_a.start()
    await hub_b.start()

    socket_b = DummyNotificationSocket()
    await hub_b.register(USERS["member"].id, socket_b)

    payload = {"type": "notification.new", "notification": {"id": "n1", "title": "Ping"}}
    await hub_a.publish_to_user(USERS["member"].id, payload)

    for _ in range(20):
        if socket_b.sent:
            break
        await asyncio.sleep(0.01)

    assert socket_b.sent == [payload]
    await hub_a.close()
    await hub_b.close()
    await bus.close()


def test_invitation_task_chat_and_activity_create_persistent_notifications(
    client: TestClient, repo: InMemoryRepository, active_user_holder: dict
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)

    # 1. Workspace invitation notifies outsider (while outsider is offline!)
    inv_res = client.post(
        f"/api/workspaces/{ws_id}/invitations",
        json={"email": USERS["outsider"].email, "role": "member"},
    )
    assert inv_res.status_code == 201

    # 2. Task assignment notifies member
    task_res = client.post(
        f"/api/workspaces/{ws_id}/tasks",
        json={
            "title": "Implement RBAC",
            "priority": "high",
            "assignee_id": USERS["member"].id,
        },
    )
    assert task_res.status_code == 201

    # 3. Chat message notifies other members (not sender)
    msg_res = client.post(
        f"/api/workspaces/{ws_id}/messages",
        json={"content": "Please review PR #12", "client_message_id": str(uuid4())},
    )
    assert msg_res.status_code == 201

    # 4. Creating a note notifies other members about workspace activity
    note_res = client.post(
        f"/api/workspaces/{ws_id}/notes",
        json={"title": "Release Checklist"},
    )
    assert note_res.status_code == 201

    # Member checks persisted notifications & unread count
    active_user_holder["user"] = USERS["member"]
    notif_list = client.get("/api/notifications").json()
    types = [item["type"] for item in notif_list["items"]]
    assert "task_assigned" in types
    assert "workspace_message" in types
    assert "workspace_activity" in types
    assert notif_list["unread_count"] == 3

    # Mark one as read, then mark all as read
    first_id = notif_list["items"][0]["id"]
    mark_one = client.patch(f"/api/notifications/{first_id}/read")
    assert mark_one.status_code == 200
    assert mark_one.json()["is_read"] is True
    assert client.get("/api/notifications").json()["unread_count"] == 2

    # Another user cannot mark member's notification as read
    active_user_holder["user"] = USERS["admin"]
    assert client.patch(f"/api/notifications/{first_id}/read").status_code == 403

    active_user_holder["user"] = USERS["member"]
    mark_all = client.post("/api/notifications/read-all")
    assert mark_all.status_code == 200
    assert mark_all.json()["unread_count"] == 0

    # Outsider comes online and opens WebSocket -> receives pending invitation notification
    active_user_holder["user"] = USERS["outsider"]
    with client.websocket_connect("/ws/notifications?token=outsider") as ws:
        ready = ws.receive_json()
        assert ready["type"] == "notifications.ready"
        assert ready["unread_count"] == 1
        assert ready["items"][0]["type"] == "workspace_invitation"


def test_realtime_websocket_delivers_new_notification_when_online(
    client: TestClient, repo: InMemoryRepository, active_user_holder: dict
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)

    active_user_holder["user"] = USERS["member"]
    with client.websocket_connect("/ws/notifications?token=member") as member_ws:
        ready = member_ws.receive_json()
        assert ready["type"] == "notifications.ready"
        assert ready["unread_count"] == 0

        # Owner assigns a task to member while member is connected
        active_user_holder["user"] = USERS["owner"]
        res = client.post(
            f"/api/workspaces/{ws_id}/tasks",
            json={"title": "Fix Redis timeout", "assignee_id": USERS["member"].id},
        )
        assert res.status_code == 201

        pushed = member_ws.receive_json()
        assert pushed["type"] == "notification.new"
        assert pushed["notification"]["type"] == "task_assigned"
        assert "Fix Redis timeout" in pushed["notification"]["title"]
