from uuid import uuid4

from finguard.models import Membership


def test_authenticated_local_user_can_create_first_admin_workspace(client, user, db_session):
    response = client.post(
        "/api/v1/workspaces", json={"name": "First Workspace", "slug": f"first-{uuid4().hex[:8]}"}
    )
    assert response.status_code == 201
    workspace = response.json()
    assert workspace["role"] == "admin"
    assert db_session.get(Membership, (workspace["id"], user.id)).role == "admin"


def test_workspace_membership_invite_and_role_management(client, user, tenant, db_session):
    admin = db_session.get(Membership, (tenant.id, user.id))
    admin.role = "admin"
    db_session.flush()
    invited = client.post(
        f"/api/v1/tenants/{tenant.id}/members/invitations",
        json={"email": "new.member@example.test", "role": "approver"},
    )
    assert invited.status_code == 201
    member_id = invited.json()["user_id"]
    assert invited.json()["role"] == "approver"
    changed = client.patch(
        f"/api/v1/tenants/{tenant.id}/members/{member_id}", json={"role": "member"}
    )
    assert changed.status_code == 200
    assert changed.json()["role"] == "member"
    assert client.get(f"/api/v1/tenants/{tenant.id}/members").status_code == 200


def test_last_admin_cannot_be_demoted_or_removed(client, user, tenant, db_session):
    membership = db_session.get(Membership, (tenant.id, user.id))
    membership.role = "admin"
    db_session.flush()
    demote = client.patch(f"/api/v1/tenants/{tenant.id}/members/{user.id}", json={"role": "member"})
    remove = client.delete(f"/api/v1/tenants/{tenant.id}/members/{user.id}")
    assert demote.status_code == 409
    assert remove.status_code == 409


def test_non_admin_cannot_manage_workspace_members(client, tenant):
    response = client.get(f"/api/v1/tenants/{tenant.id}/members")
    assert response.status_code == 403
