"""Tests for workspace CRUD, membership access control, and role permissions."""

from fastapi.testclient import TestClient

from tests.conftest import InMemoryRepository, USERS


def _seed_workspace_with_roles(client: TestClient, repo: InMemoryRepository) -> str:
    """Create a workspace owned by USERS['owner'], with admin and member added."""
    res = client.post("/api/workspaces", json={"name": "Core Platform"})
    assert res.status_code == 201
    ws_id = res.json()["id"]

    repo.create_profile(USERS["admin"].id, "admin_user")
    repo.create_profile(USERS["member"].id, "member_user")
    repo.add_member(ws_id, USERS["admin"].id, "admin")
    repo.add_member(ws_id, USERS["member"].id, "member")
    return ws_id


def test_create_list_rename_delete_workspace_lifecycle(client: TestClient) -> None:
    create_res = client.post("/api/workspaces", json={"name": "  SyncSpace Alpha  "})
    assert create_res.status_code == 201
    ws = create_res.json()
    assert ws["name"] == "SyncSpace Alpha"
    assert ws["role"] == "owner"

    list_res = client.get("/api/workspaces")
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    rename_res = client.patch(f"/api/workspaces/{ws['id']}", json={"name": "SyncSpace Beta"})
    assert rename_res.status_code == 200
    assert rename_res.json()["name"] == "SyncSpace Beta"

    del_res = client.delete(f"/api/workspaces/{ws['id']}")
    assert del_res.status_code == 204

    assert client.get(f"/api/workspaces/{ws['id']}").status_code == 404


def test_workspace_input_validation(client: TestClient) -> None:
    empty_name = client.post("/api/workspaces", json={"name": "   "})
    assert empty_name.status_code == 422

    bad_uuid = client.get("/api/workspaces/not-a-uuid")
    assert bad_uuid.status_code == 422


def test_membership_access_restricted_to_members(
    client: TestClient, repo: InMemoryRepository, active_user_holder: dict
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)

    # Outsider cannot see workspace in list, fetch it, or list its members
    active_user_holder["user"] = USERS["outsider"]
    assert client.get("/api/workspaces").json() == []
    assert client.get(f"/api/workspaces/{ws_id}").status_code == 403
    assert client.get(f"/api/workspaces/{ws_id}/members").status_code == 403


def test_role_permissions_for_rename_and_delete(
    client: TestClient, repo: InMemoryRepository, active_user_holder: dict
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)

    # Member cannot rename or delete
    active_user_holder["user"] = USERS["member"]
    assert client.patch(f"/api/workspaces/{ws_id}", json={"name": "Hacked"}).status_code == 403
    assert client.delete(f"/api/workspaces/{ws_id}").status_code == 403

    # Admin can rename, but cannot delete (owner-only)
    active_user_holder["user"] = USERS["admin"]
    rename_res = client.patch(f"/api/workspaces/{ws_id}", json={"name": "Renamed by Admin"})
    assert rename_res.status_code == 200
    assert rename_res.json()["name"] == "Renamed by Admin"
    assert client.delete(f"/api/workspaces/{ws_id}").status_code == 403


def test_member_role_updates_and_removals(
    client: TestClient, repo: InMemoryRepository, active_user_holder: dict
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)

    # Admin cannot promote/demote roles (owner-only)
    active_user_holder["user"] = USERS["admin"]
    res_admin_role = client.patch(
        f"/api/workspaces/{ws_id}/members/{USERS['member'].id}",
        json={"role": "admin"},
    )
    assert res_admin_role.status_code == 403

    # Owner promotes member to admin
    active_user_holder["user"] = USERS["owner"]
    res_promote = client.patch(
        f"/api/workspaces/{ws_id}/members/{USERS['member'].id}",
        json={"role": "admin"},
    )
    assert res_promote.status_code == 200
    assert res_promote.json()["role"] == "admin"

    # Owner cannot have role changed or be removed
    assert (
        client.patch(
            f"/api/workspaces/{ws_id}/members/{USERS['owner'].id}",
            json={"role": "member"},
        ).status_code
        == 400
    )
    assert (
        client.delete(f"/api/workspaces/{ws_id}/members/{USERS['owner'].id}").status_code == 400
    )

    # Member can leave workspace on their own
    active_user_holder["user"] = USERS["member"]
    assert (
        client.delete(f"/api/workspaces/{ws_id}/members/{USERS['member'].id}").status_code == 204
    )
