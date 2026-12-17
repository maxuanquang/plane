# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from uuid import uuid4

import pytest
from django.core.cache import cache
from django.test import Client
from django.utils import timezone

from plane.company_sso.models import Identity
from plane.db.models import Profile, Project, ProjectMemberInvite, User, WorkspaceMember, WorkspaceMemberInvite
from plane.license.models import Instance, InstanceAdmin
from .test_gateway import HEADERS, TENANT

pytestmark = [pytest.mark.contract, pytest.mark.django_db]
SESSION = "/api/company-sso/v1/session/"
WEB = "https://testserver"
EMAIL = "lan@corp.example"


@pytest.fixture
def browser(settings, mock_celery):
    cache.delete_pattern("throttle_anon_*")
    settings.SSO_MODE = "required"
    settings.COMPANY_EMAIL_DOMAIN = "corp.example"
    settings.ENTRA_TENANT_ID = TENANT
    settings.WEB_URL = WEB
    return Client(headers={**HEADERS, "Origin": WEB}, enforce_csrf_checks=True)


def post(browser, path, data=None):
    token = browser.get("/auth/get-csrf-token/", secure=True).json()["csrf_token"]
    return browser.post(path, data or {}, secure=True, HTTP_X_CSRFTOKEN=token)


def test_mode_off(client, settings):
    settings.SSO_MODE = "off"
    assert client.get(SESSION).status_code == 404


def test_provisioning_and_logout(browser):
    assert browser.get(SESSION).status_code == 401
    assert browser.post(SESSION, secure=True).status_code == 403
    assert not User.objects.filter(email=EMAIL).exists()
    assert post(browser, SESSION).json() == {"status": "waiting"}
    assert post(browser, SESSION).json() == {"status": "waiting"}
    linked = Identity.objects.get()
    assert linked.user.email == EMAIL
    assert not linked.user.has_usable_password()
    assert not linked.user.is_email_verified
    assert Profile.objects.filter(user=linked.user).count() == 1
    assert not WorkspaceMember.objects.filter(member=linked.user).exists()
    assert browser.post("/auth/sign-out/", secure=True).status_code == 403
    assert post(browser, "/auth/sign-out/").url == "/oauth2/sign_out"
    assert browser.get(SESSION).status_code == 401


def test_session_mismatch_and_disabled_identity(browser):
    assert post(browser, SESSION).status_code == 200
    assert browser.get("/api/users/me/", HTTP_X_GATEWAY_OBJECT_ID=str(uuid4())).status_code == 401
    assert browser.get(SESSION).status_code == 401
    assert post(browser, SESSION).status_code == 200
    Identity.objects.update(disabled_at=timezone.now())
    assert browser.get("/api/users/me/").status_code in (401, 403)
    assert post(browser, SESSION).status_code == 403


def test_existing_address_never_autolinks(browser):
    User.objects.create(username="old", email=EMAIL)
    assert post(browser, SESSION).status_code == 403
    assert not Identity.objects.exists()


def test_waiting_cannot_join_by_project_or_bypass_sign_in(browser, workspace):
    assert post(browser, SESSION).status_code == 200
    project = Project.objects.create(name="Project", workspace=workspace, identifier="PR")
    invite = ProjectMemberInvite.objects.create(project=project, email=EMAIL, token="invite")
    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/join/{invite.id}/"
    assert browser.post(url, {"token": "invite", "accepted": True}, content_type="application/json").status_code == 403
    assert not WorkspaceMember.objects.filter(member__email=EMAIL).exists()
    for url in (
        "/api/workspaces/",
        "/api/v1/workspaces/any/invitations/",
        "/api/public/",
        "/api/users/me/email/",
        "/auth/sign-in/",
        "/auth/spaces/sign-up/",
        "/api/instances/admins/sign-up/",
    ):
        assert browser.post(url).status_code == 403


def test_link_requires_confirmation_and_correct_recipient(browser, workspace):
    assert post(browser, SESSION).status_code == 200
    invite = WorkspaceMemberInvite.objects.create(
        workspace=workspace, email=EMAIL, role=15, token="invite", message="token=invite"
    )
    url = f"/api/workspaces/{workspace.slug}/invitations/{invite.id}/join/"
    assert "message" not in browser.get(url).json()
    assert browser.get("/api/users/me/workspaces/invitations/").json() == []
    for accepted, token in (("false", "invite"), (True, "wrong")):
        result = browser.post(url, {"accepted": accepted, "token": token}, content_type="application/json")
        assert result.status_code in (400, 403)
    assert browser.get(SESSION).json() == {"status": "waiting"}
    assert browser.post(url, {"accepted": True, "token": "invite"}, content_type="application/json").status_code == 200
    assert browser.get(SESSION).json() == {"status": "active"}
    assert WorkspaceMember.objects.get(member__email=EMAIL, workspace=workspace).role == 15
    assert browser.post(f"/api/workspaces/{workspace.slug}/invitations/").status_code == 403
    assert browser.post("/api/workspaces/").status_code == 403


def test_declined_invitation_cannot_be_claimed_by_id(browser, workspace):
    assert post(browser, SESSION).status_code == 200
    User.objects.filter(email=EMAIL).update(is_email_verified=True)
    invite = WorkspaceMemberInvite.objects.create(workspace=workspace, email=EMAIL, token="invite")
    url = f"/api/workspaces/{workspace.slug}/invitations/{invite.id}/join/"
    assert browser.post(url, {"accepted": False, "token": "invite"}, content_type="application/json").status_code == 200
    response = browser.post(
        "/api/users/me/workspaces/invitations/", {"invitations": [str(invite.id)]}, content_type="application/json"
    )
    assert response.status_code in (400, 403)
    assert not WorkspaceMember.objects.filter(member__email=EMAIL).exists()


def test_admin_requires_password_and_current_role(browser):
    assert post(browser, SESSION).status_code == 200
    user = Identity.objects.get().user
    instance = Instance.objects.create(instance_name="Test", last_checked_at=timezone.now(), is_setup_done=True)
    admin = InstanceAdmin.objects.create(user=user, instance=instance, role=20)
    path = "/api/instances/admins/sign-in/"
    credentials = {"email": EMAIL, "password": "test-pass"}
    assert post(browser, path, credentials).status_code == 403
    user.set_password(credentials["password"])
    user.save()
    assert post(browser, path, credentials).status_code == 302
    assert browser.get("/api/instances/admins/me/").status_code == 200
    admin.delete()
    assert browser.get("/api/instances/admins/me/").status_code in (401, 403)


def test_only_admin_can_invite_an_active_linked_user(browser, workspace):
    assert post(browser, SESSION).status_code == 200
    member = WorkspaceMember.objects.create(member=Identity.objects.get().user, workspace=workspace, role=20)
    url = f"/api/workspaces/{workspace.slug}/invitations/"
    data = {"emails": [{"email": "unlinked@corp.example", "role": 15}]}
    assert browser.post(url, data, content_type="application/json").status_code == 400
    other = User.objects.create(username="another", email="unlinked@corp.example")
    Identity.objects.create(user=other, tenant_id=TENANT, object_id=uuid4())
    assert browser.post(url, data, content_type="application/json").status_code == 200
    assert "token=" in browser.get(url).json()[0]["invite_link"]
    member.role = 15
    member.save()
    assert browser.get(url).status_code == 403


def test_cross_workspace_invitation_and_wrong_email_are_denied(browser, workspace, create_user):
    assert post(browser, SESSION).status_code == 200
    from plane.db.models import Workspace

    other = Workspace.objects.create(owner=create_user, slug="other", name="Other")
    WorkspaceMember.objects.create(member=Identity.objects.get().user, workspace=other, role=15)
    invite = WorkspaceMemberInvite.objects.create(workspace=workspace, email=create_user.email, token="invite")
    assert browser.get(f"/api/workspaces/{workspace.slug}/invitations/{invite.id}/join/").status_code in (403, 404)
    project = Project.objects.create(name="Project", workspace=workspace, identifier="PR")
    invite = ProjectMemberInvite.objects.create(project=project, email=EMAIL, token="invite")
    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/join/{invite.id}/"
    listing = f"/api/users/me/workspaces/{workspace.slug}/projects/invitations/"
    assert browser.get(listing).status_code == 403
    assert browser.get(f"/api/users/me/workspaces/{other.slug}/projects/invitations/").json() == []
    assert browser.get(url).status_code in (403, 404)
    result = browser.post(url, {"accepted": True, "token": "invite"}, content_type="application/json")
    assert result.status_code in (403, 404)
    assert not WorkspaceMember.objects.filter(workspace=workspace, member__email=EMAIL).exists()
    WorkspaceMember.objects.create(workspace=workspace, member=Identity.objects.get().user, role=15)
    visible = browser.get(listing).json()
    assert [item["id"] for item in visible] == [str(invite.id)]
    assert "token" not in visible[0]


def test_upn_change_without_local_session_locks_old_identity(browser):
    assert post(browser, SESSION).status_code == 200
    identity = Identity.objects.get()
    changed = Client(headers={**HEADERS, "X-Gateway-Username": "other@corp.example", "Origin": WEB})
    assert post(changed, SESSION).status_code == 403
    identity.refresh_from_db()
    assert identity.disabled_at is not None
    assert identity.session_version == 2
    assert browser.get(SESSION).status_code == 401
    assert not User.objects.filter(email="other@corp.example").exists()


def test_browser_needs_gateway_and_internal_caller_needs_a_valid_cookie(browser):
    assert post(browser, SESSION).status_code == 200
    internal = Client()
    internal.cookies = browser.cookies.copy()
    assert internal.get("/api/users/me/").status_code == 403
    assert internal.get("/api/users/me/", HTTP_HOST="api:8000").status_code == 200
    assert internal.get(SESSION, HTTP_HOST="api:8000").status_code == 403
    assert browser.get("/api/users/me/", HTTP_X_API_KEY="unused").status_code == 403
    Identity.objects.update(session_version=2)
    assert internal.get("/api/users/me/", HTTP_HOST="api:8000").status_code == 401


def test_claim_verified_invite_from_pending_list(browser, workspace):
    assert post(browser, SESSION).status_code == 200
    User.objects.filter(email=EMAIL).update(is_email_verified=True)
    invite = WorkspaceMemberInvite.objects.create(workspace=workspace, email=EMAIL, token="invite", role=15)
    url = "/api/users/me/workspaces/invitations/"
    result = browser.post(url, {"invitations": [str(invite.id), str(uuid4())]}, content_type="application/json")
    assert result.status_code == 400
    assert browser.get(SESSION).json() == {"status": "waiting"}
    result = browser.post(url, {"invitations": [str(invite.id)]}, content_type="application/json")
    assert result.status_code == 204
    assert browser.get(SESSION).json() == {"status": "active"}


def test_off_has_no_post_endpoint(settings):
    settings.SSO_MODE = "off"
    assert Client(enforce_csrf_checks=True).post(SESSION).status_code == 404


def test_logout_preserves_other_browsers(browser):
    second = Client(headers={**HEADERS, "Origin": WEB})
    assert post(browser, SESSION).status_code == 200
    assert post(second, SESSION).status_code == 200
    assert post(browser, "/auth/sign-out/").status_code == 302
    assert second.get(SESSION).status_code == 200


def test_bootstrap_budget_is_per_verified_identity(browser):
    for _ in range(30):
        oid = str(uuid4())
        for url in ("/auth/get-csrf-token/", "/api/instances/"):
            assert browser.get(url, HTTP_X_GATEWAY_OBJECT_ID=oid).status_code == 200


@pytest.mark.django_db(transaction=True)
def test_off_dispatches_only_after_the_invite_is_visible(settings, workspace, session_client, monkeypatch):
    from django.db import connection

    settings.SSO_MODE = "off"
    settings.WEB_URL = WEB
    visible = []

    def dispatch(email, workspace_id, token, *_):
        # A Celery worker reads independently of the request's transaction.
        reader = connection.copy()
        try:
            with reader.cursor() as cursor:
                cursor.execute(
                    "SELECT 1 FROM workspace_member_invites WHERE workspace_id = %s AND token = %s AND email = %s",
                    (workspace_id, token, email),
                )
                visible.append(cursor.fetchone())
        finally:
            reader.close()

    monkeypatch.setattr("plane.app.views.workspace.invite.workspace_invitation.delay", dispatch)
    response = session_client.post(
        f"/api/workspaces/{workspace.slug}/invitations/",
        {"emails": [{"email": EMAIL, "role": 15}]},
        format="json",
    )
    assert response.status_code == 200
    assert visible == [(1,)]
