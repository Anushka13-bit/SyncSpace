"""Tests for distributed workspace presence across multiple FastAPI instances."""

import asyncio
from typing import Any

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketState

from app.core.pubsub import InProcessBus
from app.services.presence_hub import PresenceHub
from app.services.presence_service import InMemoryPresenceStore, PresenceService
from tests.conftest import InMemoryRepository, USERS
from tests.test_workspaces import _seed_workspace_with_roles


class DummyPresenceSocket:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.client_state = WebSocketState.CONNECTED

    async def send_json(self, data: dict[str, Any]) -> None:
        self.sent.append(data)


async def test_presence_consistent_across_two_instances() -> None:
    bus = InProcessBus()
    await bus.connect()
    shared_store = InMemoryPresenceStore()

    service_a = PresenceService(shared_store, ttl_seconds=45)
    service_b = PresenceService(shared_store, ttl_seconds=45)
    hub_a = PresenceHub(bus)
    hub_b = PresenceHub(bus)
    await hub_a.start()
    await hub_b.start()

    ws_id = "11111111-1111-1111-1111-111111111111"
    socket_a = DummyPresenceSocket()
    socket_b = DummyPresenceSocket()
    await hub_a.register(ws_id, socket_a)
    await hub_b.register(ws_id, socket_b)

    # User 1 joins on Instance A, User 2 joins on Instance B
    sid_a, _ = await service_a.join(
        workspace_id=ws_id, user_id=USERS["owner"].id, username="owner"
    )
    _, members_b = await service_b.join(
        workspace_id=ws_id, user_id=USERS["member"].id, username="member_user"
    )
    await hub_b.publish_snapshot(ws_id, [m.model_dump(mode="json") for m in members_b])

    for _ in range(20):
        if socket_a.sent and socket_b.sent:
            break
        await asyncio.sleep(0.01)

    assert len(socket_a.sent[-1]["members"]) == 2
    assert len(socket_b.sent[-1]["members"]) == 2

    # User 1 disconnects from Instance A -> Instance B sees 1 member
    remaining = await service_a.leave(ws_id, sid_a)
    await hub_a.publish_snapshot(ws_id, [m.model_dump(mode="json") for m in remaining])

    for _ in range(20):
        if len(socket_b.sent) >= 2:
            break
        await asyncio.sleep(0.01)

    assert len(socket_b.sent[-1]["members"]) == 1
    assert socket_b.sent[-1]["members"][0]["username"] == "member_user"

    await hub_a.close()
    await hub_b.close()
    await bus.close()


def test_presence_websocket_and_rest_snapshot(
    client: TestClient, repo: InMemoryRepository
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)

    with client.websocket_connect(f"/ws/workspaces/{ws_id}/presence?token=owner") as ws:
        ready = ws.receive_json()
        assert ready["type"] == "presence.ready"
        assert len(ready["members"]) == 1

        snapshot = ws.receive_json()
        assert snapshot["type"] == "presence.snapshot"
        assert len(snapshot["members"]) == 1

        rest = client.get(f"/api/workspaces/{ws_id}/presence")
        assert rest.status_code == 200
        assert len(rest.json()["members"]) == 1

        ws.send_json({"type": "ping"})
        assert ws.receive_json()["type"] == "pong"
