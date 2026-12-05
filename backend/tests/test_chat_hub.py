"""Tests for ChatHub fan-out across multiple simulated backend instances."""

import asyncio
from typing import Any

from starlette.websockets import WebSocketState

from app.core.pubsub import InProcessBus
from app.services.chat_hub import ChatHub


class DummySocket:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.client_state = WebSocketState.CONNECTED

    async def send_json(self, data: dict[str, Any]) -> None:
        self.sent.append(data)


async def test_pubsub_reaches_clients_on_other_instances() -> None:
    bus = InProcessBus()
    await bus.connect()
    hub_a = ChatHub(bus)
    hub_b = ChatHub(bus)
    await hub_a.start()
    await hub_b.start()

    socket_a = DummySocket()
    socket_b = DummySocket()
    await hub_a.register("workspace-1", socket_a)
    await hub_b.register("workspace-1", socket_b)

    payload = {"type": "chat.message", "message": {"id": "m1", "content": "hi"}}
    await hub_a.publish("workspace-1", payload)

    for _ in range(20):
        if socket_a.sent and socket_b.sent:
            break
        await asyncio.sleep(0.01)

    assert socket_a.sent == [payload]
    assert socket_b.sent == [payload]

    await hub_a.close()
    await hub_b.close()
    await bus.close()


async def test_rooms_are_isolated_by_workspace() -> None:
    bus = InProcessBus()
    await bus.connect()
    hub = ChatHub(bus)
    await hub.start()

    room_a = DummySocket()
    room_b = DummySocket()
    await hub.register("workspace-a", room_a)
    await hub.register("workspace-b", room_b)

    await hub.publish("workspace-a", {"type": "chat.message", "message": {"id": "only-a"}})

    for _ in range(20):
        if room_a.sent:
            break
        await asyncio.sleep(0.01)

    assert room_a.sent[0]["message"]["id"] == "only-a"
    assert room_b.sent == []

    await hub.close()
    await bus.close()
