"""Tests for workspace invitation creation, acceptance, decline, and revocation."""

from fastapi.testclient import TestClient

from tests.conftest import InMemoryRepository, USERS


def test_invite_and_accept_flow(
    client: TestClient, active_user_holder: dict
) -> None:
    ws_id = client.post("/api/workspaces", json={"name": "Design Lab"}).json()["id"]

    # Owner invites member@syncspace.dev as admin
    invite_res = client.post(
        f"/api/workspaces/{ws_id}/invitations",
        json={"email": USERS["member"].email, "role": "admin"},
    )
    assert invite_res.status_code == 201
    inv = invite_res.json()
    assert inv["status"] == "pending"
    assert inv["role"] == "admin"

    # Duplicate pending invite returns 409 Conflict
    dup_res = client.post(
        f"/api/workspaces/{ws_id}/invitations",
        json={"email": USERS["member"].email, "role": "member"},
    )
    assert dup_res.status_code == 409

    # Invitee sees the invitation and accepts it
    active_user_holder["user"] = USERS["member"]
    my_invites = client.get("/api/invitations/me").json()
    assert len(my_invites) == 1
    assert my_invites[0]["workspace_name"] == "Design Lab"

    accept_res = client.post(f"/api/invitations/{inv['id']}/accept")
    assert accept_res.status_code == 200
    assert accept_res.json()["status"] == "accepted"

    # Invitee can now access the workspace with role 'admin'
    ws_res = client.get(f"/api/workspaces/{ws_id}")
    assert ws_res.status_code == 200
    assert ws_res.json()["role"] == "admin"


def test_invite_decline_and_wrong_recipient_blocked(
    client: TestClient, active_user_holder: dict
) -> None:
    ws_id = client.post("/api/workspaces", json={"name": "Infra"}).json()["id"]
    inv = client.post(
        f"/api/workspaces/{ws_id}/invitations",
        json={"email": USERS["outsider"].email, "role": "member"},
    ).json()

    # Wrong user cannot accept someone else's invitation
    active_user_holder["user"] = USERS["member"]
    assert client.post(f"/api/invitations/{inv['id']}/accept").status_code == 403

    # Intended recipient declines
    active_user_holder["user"] = USERS["outsider"]
    decline_res = client.post(f"/api/invitations/{inv['id']}/decline")
    assert decline_res.status_code == 200
    assert decline_res.json()["status"] == "declined"

    # Outsider still does not have workspace access
    assert client.get(f"/api/workspaces/{ws_id}").status_code == 403


def test_only_owner_or_admin_can_invite_and_revoke(
    client: TestClient, repo: InMemoryRepository, active_user_holder: dict
) -> None:
    ws_id = client.post("/api/workspaces", json={"name": "API Team"}).json()["id"]
    repo.create_profile(USERS["member"].id, "regular_member")
    repo.add_member(ws_id, USERS["member"].id, "member")

    # Regular member cannot invite or list workspace invitations
    active_user_holder["user"] = USERS["member"]
    assert (
        client.post(
            f"/api/workspaces/{ws_id}/invitations",
            json={"email": USERS["outsider"].email, "role": "member"},
        ).status_code
        == 403
    )
    assert client.get(f"/api/workspaces/{ws_id}/invitations").status_code == 403

    # Owner creates and revokes an invitation
    active_user_holder["user"] = USERS["owner"]
    inv = client.post(
        f"/api/workspaces/{ws_id}/invitations",
        json={"email": USERS["outsider"].email, "role": "member"},
    ).json()
    revoke_res = client.delete(f"/api/workspaces/{ws_id}/invitations/{inv['id']}")
    assert revoke_res.status_code == 200
    assert revoke_res.json()["status"] == "revoked"

    # Outsider cannot accept a revoked invitation
    active_user_holder["user"] = USERS["outsider"]
    assert client.post(f"/api/invitations/{inv['id']}/accept").status_code == 400


def test_invitation_input_validation(client: TestClient) -> None:
    ws_id = client.post("/api/workspaces", json={"name": "Validation Lab"}).json()["id"]

    # Invalid email and invalid role ('owner' cannot be invited)
    assert (
        client.post(
            f"/api/workspaces/{ws_id}/invitations",
            json={"email": "not-an-email", "role": "member"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/workspaces/{ws_id}/invitations",
            json={"email": "guest@syncspace.dev", "role": "owner"},
        ).status_code
        == 422
    )
    # Cannot invite self
    assert (
        client.post(
            f"/api/workspaces/{ws_id}/invitations",
            json={"email": USERS["owner"].email, "role": "member"},
        ).status_code
        == 400
    )
