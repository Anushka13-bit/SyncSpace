"""Tests for workspace chat REST history, membership, dedup, and WebSockets."""

from uuid import uuid4

from fastapi.testclient import TestClient

from tests.conftest import InMemoryRepository, USERS
from tests.test_workspaces import _seed_workspace_with_roles


def test_chat_history_requires_membership(
    client: TestClient, repo: InMemoryRepository, active_user_holder: dict
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)

    send = client.post(
        f"/api/workspaces/{ws_id}/messages",
        json={"content": "hello from owner", "client_message_id": str(uuid4())},
    )
    assert send.status_code == 201
    body = send.json()
    assert body["content"] == "hello from owner"
    assert body["sender_name"]

    history = client.get(f"/api/workspaces/{ws_id}/messages")
    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["sender_name"]

    active_user_holder["user"] = USERS["outsider"]
    assert client.get(f"/api/workspaces/{ws_id}/messages").status_code == 403
    assert (
        client.post(
            f"/api/workspaces/{ws_id}/messages",
            json={"content": "nope"},
        ).status_code
        == 403
    )


def test_duplicate_client_message_id_is_idempotent(
    client: TestClient, repo: InMemoryRepository
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)
    client_message_id = str(uuid4())
    payload = {"content": "same note", "client_message_id": client_message_id}

    first = client.post(f"/api/workspaces/{ws_id}/messages", json=payload)
    second = client.post(f"/api/workspaces/{ws_id}/messages", json=payload)

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    assert len(client.get(f"/api/workspaces/{ws_id}/messages").json()) == 1


def test_empty_message_is_rejected(client: TestClient, repo: InMemoryRepository) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)
    res = client.post(f"/api/workspaces/{ws_id}/messages", json={"content": "   "})
    assert res.status_code == 422


def test_catch_up_after_id(client: TestClient, repo: InMemoryRepository) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)
    first = client.post(
        f"/api/workspaces/{ws_id}/messages",
        json={"content": "one", "client_message_id": str(uuid4())},
    ).json()
    second = client.post(
        f"/api/workspaces/{ws_id}/messages",
        json={"content": "two", "client_message_id": str(uuid4())},
    ).json()

    missed = client.get(f"/api/workspaces/{ws_id}/messages", params={"after_id": first["id"]})
    assert missed.status_code == 200
    contents = [row["content"] for row in missed.json()]
    assert contents == ["two"]
    assert missed.json()[0]["id"] == second["id"]


def test_websocket_delivers_messages_to_members(
    client: TestClient, repo: InMemoryRepository
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)
    client_message_id = str(uuid4())

    with client.websocket_connect(f"/ws/workspaces/{ws_id}/chat?token=test") as socket:
        ready = socket.receive_json()
        assert ready["type"] == "chat.ready"
        assert ready["messages"] == []

        socket.send_json(
            {
                "type": "chat.send",
                "content": "live hello",
                "client_message_id": client_message_id,
            }
        )

        events = [socket.receive_json(), socket.receive_json()]
        types = {event["type"] for event in events}
        assert types == {"chat.ack", "chat.message"}
        ack = next(event for event in events if event["type"] == "chat.ack")
        assert ack["message"]["content"] == "live hello"
        assert ack["message"]["sender_name"]

        socket.send_json({"type": "ping"})
        assert socket.receive_json()["type"] == "pong"

    history = client.get(f"/api/workspaces/{ws_id}/messages")
    assert any(row["content"] == "live hello" for row in history.json())


def test_websocket_rejects_non_members(
    client: TestClient, repo: InMemoryRepository, active_user_holder: dict
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)
    active_user_holder["user"] = USERS["outsider"]

    with client.websocket_connect(f"/ws/workspaces/{ws_id}/chat?token=test") as socket:
        error = socket.receive_json()
        assert error["type"] == "error"
        assert "not a member" in error["detail"].lower()


def test_websocket_duplicate_client_message_id_does_not_rebroadcast(
    client: TestClient, repo: InMemoryRepository, active_user_holder: dict
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)
    dedup_id = str(uuid4())

    with client.websocket_connect(f"/ws/workspaces/{ws_id}/chat?token=owner") as owner_ws:
        assert owner_ws.receive_json()["type"] == "chat.ready"

        active_user_holder["user"] = USERS["member"]
        with client.websocket_connect(f"/ws/workspaces/{ws_id}/chat?token=member") as member_ws:
            assert member_ws.receive_json()["type"] == "chat.ready"

            # First send reaches both sockets
            owner_ws.send_json(
                {
                    "type": "chat.send",
                    "content": "dedup check",
                    "client_message_id": dedup_id,
                }
            )
            owner_events = [owner_ws.receive_json(), owner_ws.receive_json()]
            assert {e["type"] for e in owner_events} == {"chat.ack", "chat.message"}
            broadcast = member_ws.receive_json()
            assert broadcast["type"] == "chat.message"
            assert broadcast["message"]["content"] == "dedup check"

            # Retry with same client_message_id returns ack to sender only, no duplicate broadcast
            owner_ws.send_json(
                {
                    "type": "chat.send",
                    "content": "dedup check",
                    "client_message_id": dedup_id,
                }
            )
            retry_ack = owner_ws.receive_json()
            assert retry_ack["type"] == "chat.ack"
            assert retry_ack["message"]["id"] == broadcast["message"]["id"]

            # Verify member_ws sees ping/pong cleanly with no extra chat.message
            member_ws.send_json({"type": "ping"})
            assert member_ws.receive_json()["type"] == "pong"


def test_websocket_rejects_unauthenticated_connection(
    repo: InMemoryRepository,
) -> None:
    from unittest.mock import MagicMock
    from app.api.deps import get_repository
    from app.core.supabase import get_supabase_admin
    from app.main import create_app
    import pytest
    from starlette.websockets import WebSocketDisconnect

    app = create_app()
    app.dependency_overrides[get_repository] = lambda: repo
    app.dependency_overrides[get_supabase_admin] = lambda: MagicMock()

    with TestClient(app) as unauth_client:
        with pytest.raises(WebSocketDisconnect):
            with unauth_client.websocket_connect(
                f"/ws/workspaces/{uuid4()}/chat"
            ):
                pass
