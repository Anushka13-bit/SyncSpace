"""Tests for Supabase token verification and user profile endpoints."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.supabase import verify_supabase_token
from app.main import create_app
from tests.conftest import USERS


def test_missing_bearer_token_returns_401() -> None:
    app = create_app()
    # Provide non-placeholder config via dependency override to hit HTTPBearer check
    from app.core.supabase import get_supabase_admin

    app.dependency_overrides[get_supabase_admin] = lambda: MagicMock()
    unauth_client = TestClient(app)

    response = unauth_client.get("/api/profiles/me")
    assert response.status_code == 401
    assert response.json()["detail"] == "Missing authentication credentials."


def test_verify_supabase_token_accepts_valid_user() -> None:
    mock_client = MagicMock()
    mock_client.auth.get_user.return_value = SimpleNamespace(
        user=SimpleNamespace(id="abc-123", email="dev@syncspace.dev")
    )

    user = verify_supabase_token("valid-jwt", mock_client)
    assert user.id == "abc-123"
    assert user.email == "dev@syncspace.dev"
    mock_client.auth.get_user.assert_called_once_with("valid-jwt")


def test_verify_supabase_token_rejects_invalid_token() -> None:
    mock_client = MagicMock()
    mock_client.auth.get_user.side_effect = RuntimeError("Invalid JWT")

    with pytest.raises(HTTPException) as exc_info:
        verify_supabase_token("bad-jwt", mock_client)
    assert exc_info.value.status_code == 401


def test_get_my_profile_auto_provisions_default_profile(client: TestClient) -> None:
    response = client.get("/api/profiles/me")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == USERS["owner"].id
    assert data["email"] == USERS["owner"].email
    assert data["username"] == "owner"
    assert data["avatar_url"] is None


def test_update_profile_username_and_avatar(client: TestClient) -> None:
    response = client.patch(
        "/api/profiles/me",
        json={"username": "alice_dev", "avatar_url": "https://example.com/avatar.png"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["username"] == "alice_dev"
    assert data["avatar_url"] == "https://example.com/avatar.png"


def test_update_profile_rejects_invalid_username_and_url(client: TestClient) -> None:
    bad_username = client.patch("/api/profiles/me", json={"username": "a b!"})
    assert bad_username.status_code == 422

    bad_url = client.patch("/api/profiles/me", json={"avatar_url": "javascript:alert(1)"})
    assert bad_url.status_code == 422


def test_update_profile_rejects_duplicate_username(
    client: TestClient, active_user_holder: dict
) -> None:
    # Owner claims username "shared_name"
    res1 = client.patch("/api/profiles/me", json={"username": "shared_name"})
    assert res1.status_code == 200

    # Admin tries to claim the same username -> 409 Conflict
    active_user_holder["user"] = USERS["admin"]
    res2 = client.patch("/api/profiles/me", json={"username": "shared_name"})
    assert res2.status_code == 409
