# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from uuid import uuid4

import pytest
from django.core.cache import cache
from django.utils import timezone

from plane.company_sso.models import Identity
from plane.db.models import WorkspaceMember
from plane.db.models.session import Session

pytestmark = pytest.mark.django_db(transaction=True)
ROOT = "/api/company-sso/v1/"
SESSION = ROOT + "session/"
MINE = ROOT + "invitations/"


@pytest.fixture
def web(clock, settings, service, monkeypatch, verifier, signed, csrf_client):
    settings.SSO_CONFIG = service.config
    settings.CSRF_TRUSTED_ORIGINS = [service.config.web_url]
    clock.now = timezone.now().timestamp()
    monkeypatch.setattr("plane.company_sso.guard.AccessVerifier", lambda config: verifier)
    csrf_client.defaults.update(
        HTTP_CF_ACCESS_JWT_ASSERTION=signed(), HTTP_ORIGIN=service.config.web_url, HTTP_USER_AGENT="test"
    )
    cache.clear()
    return csrf_client


def write(web, path=SESSION, data=None, method="post", **headers):
    headers.setdefault("HTTP_X_CSRFTOKEN", web.get("/auth/get-csrf-token/").json()["csrf_token"])
    return getattr(web, method)(
        path, data if data is not None else {"intent": "initial"}, content_type="application/json", **headers
    )


def test_first_session(web):
    assert web.get(SESSION).json()["code"] == "NO_SESSION"
    assert web.post(SESSION).status_code == 403
    assert write(web, HTTP_ORIGIN="https://bad.example").status_code == 403
    assert write(web, data={"intent": "initial", "role": 20}).status_code == 400
    assert not Identity.objects.exists()
    token = web.get("/auth/get-csrf-token/").json()["csrf_token"]
    response = write(web)
    assert response.json() == {"state": "waiting", "redirect_to": "/invitations"}
    assert not WorkspaceMember.objects.exists()
    assert write(web, HTTP_X_CSRFTOKEN=token).status_code == 403
    cookie = response.cookies["session-id"]
    assert cookie["secure"] and cookie["httponly"] and cookie["samesite"] == "Lax"
    assert web.get(SESSION).json() == response.json()
    deadline = web.session["sso_deadline"]
    assert write(web).status_code == 200
    assert web.session["sso_deadline"] == deadline


def test_off(csrf_client):
    assert csrf_client.get(SESSION).status_code == 404
    assert csrf_client.get(MINE).status_code == 404
    assert csrf_client.post(SESSION).status_code == 404


def test_switch(web, signed):
    assert write(web).status_code == 200
    actor = Identity.objects.get()
    web.defaults["HTTP_CF_ACCESS_JWT_ASSERTION"] = signed(
        custom={"identity": {"tid": str(actor.tenant_id), "oid": str(uuid4())}}, email="another@corp.example"
    )
    assert write(web, data={"intent": "interactive"}).json()["code"] == "IDENTITY_CHANGED"
    assert Identity.objects.count() == 1
    assert web.get(SESSION).json()["code"] == "NO_SESSION"


def test_resume(web):
    assert write(web, data={"intent": "resume"}).status_code == 401
    assert write(web).status_code == 200
    session = web.session
    session["sso_deadline"] = 1
    session.save()
    assert web.get(SESSION).json()["code"] == "SESSION_EXPIRED"
    assert write(web, data={"intent": "resume"}).status_code == 200
    assert session.session_key != web.session.session_key
    Session.objects.filter(pk=web.session.session_key).delete()
    assert write(web, data={"intent": "resume"}).json()["code"] == "NO_SESSION"


def test_resume_loses_evidence(web, monkeypatch):
    from plane.company_sso.identity import IdentityService

    assert write(web).status_code == 200
    session = web.session
    session["sso_deadline"] = 1
    session.save()
    resolve = IdentityService.resolve

    def race(principal):
        actor = resolve(principal)
        Session.objects.filter(pk=session.session_key).delete()
        return actor

    monkeypatch.setattr(IdentityService, "resolve", race)
    assert write(web, data={"intent": "resume"}).json()["code"] == "NO_SESSION"


def test_session_write_failure(web, monkeypatch):
    def fail(*args):
        raise RuntimeError()

    monkeypatch.setattr("plane.company_sso.sessions.bind_session", fail)
    response = write(web)
    assert response.status_code == 503
    assert set(response.json()) == {"code", "request_id"}
    assert "session-id" not in response.cookies
    assert Identity.objects.count() == 1
    assert not Session.objects.filter(user_id__isnull=False).exists()


def test_throttle(web, monkeypatch):
    monkeypatch.setattr("plane.authentication.rate_limit.AuthenticationThrottle.rate", "1/minute")
    assert write(web).status_code == 200
    response = write(web)
    assert response.status_code == 429
    assert int(response["Retry-After"]) > 0


def login(web, signed, actor):
    web.defaults["HTTP_CF_ACCESS_JWT_ASSERTION"] = signed(
        email=actor.user.email, custom={"identity": {"tid": str(actor.tenant_id), "oid": str(actor.object_id)}}
    )
    response = write(web, data={"intent": "interactive"})
    assert response.status_code == 200
    return response.json()["state"]


def test_invite(web, accounts, scope, signed):
    admin, recipient = accounts
    assert login(web, signed, admin) == "active"
    collection = ROOT + f"workspaces/{scope.slug}/invitations/"
    response = write(web, collection, {"emails": [{"email": recipient.user.email, "role": 15}]})
    assert response.status_code == 201
    item = response.json()[0]
    detail = collection + item["id"] + "/"
    assert web.get(collection).json()[0]["email"] == recipient.user.email
    assert write(web, collection + str(uuid4()) + "/", {}, "delete").status_code == 404
    assert write(web, detail, {"role": 5, "revision": 1}, "patch").json()["revision"] == 2
    assert write(web, "/auth/sign-out/", {}).status_code == 204
    assert web.get(SESSION).status_code == 401
    assert login(web, signed, recipient) == "invited"
    mine = web.get(MINE).json()[0]
    assert "email" not in mine and mine["id"] == item["id"]
    accept = MINE + item["id"] + "/accept/"
    assert write(web, accept, {"role": 20, "revision": 2}).status_code == 400
    assert write(web, accept, {"revision": 1}).status_code == 409
    assert write(web, accept, {"revision": 2}).status_code == 204
    assert web.get(MINE).json() == []
    assert web.get(collection).status_code == 403
    assert web.get(SESSION).json()["state"] == "active"
    for path in ("//example.org", "https://example.org", "/god-mode", "/sign-in", f"/{scope.slug}?token=secret"):
        assert web.get(SESSION, {"next_path": path}).json()["redirect_to"] == f"/{scope.slug}"
    assert web.get(SESSION, {"next_path": f"/{scope.slug}/projects/{uuid4()}"}).status_code == 403


def test_project(web, accounts, project_scope, signed):
    admin, recipient = accounts
    WorkspaceMember.objects.create(workspace_id=project_scope.workspace_id, member=recipient.user, role=15)
    login(web, signed, admin)
    collection = ROOT + f"workspaces/{project_scope.slug}/projects/{project_scope.project_id}/invitations/"
    response = write(web, collection, {"emails": [{"email": recipient.user.email, "role": 15}]})
    assert response.status_code == 201
    detail = collection + response.json()[0]["id"] + "/"
    assert web.get(collection).json()[0]["project_id"] == str(project_scope.project_id)
    assert write(web, detail, {"role": 5, "revision": 1}, "patch").status_code == 403
    assert write(web, detail, {}, "delete").status_code == 204
    assert web.get(collection).json() == []


def test_settings(web, workspace):
    from plane.db.models import WorkspaceMemberInvite

    WorkspaceMemberInvite.objects.create(workspace=workspace, email="a@corp.example", token="legacy")
    assert write(web).status_code == 200
    assert web.get(MINE).json() == []
    assert web.get(SESSION).json()["state"] == "waiting"
    assert "invites" not in web.get("/api/users/me/settings/").json()["workspace"]


def test_session_signout_is_local(web):
    assert write(web).status_code == 200
    original = web.cookies["session-id"].value
    del web.cookies["session-id"]
    assert write(web).status_code == 200
    assert write(web, "/auth/sign-out/", {}).status_code == 204
    assert web.get(SESSION).status_code == 401
    web.cookies["session-id"] = original
    assert web.get(SESSION).status_code == 200


def test_email_change_is_durable(web, signed):
    assert write(web).status_code == 200
    del web.cookies["session-id"]
    web.defaults["HTTP_CF_ACCESS_JWT_ASSERTION"] = signed(email="replacement@corp.example")
    assert write(web).json()["code"] == "LINK_REQUIRED"
    assert Identity.objects.get().disabled_at is not None
    assert not Session.objects.filter(user_id__isnull=False).exists()


def test_deleted_membership_never_returns_workspace(web, workspace):
    from plane.db.models import Profile

    assert write(web).status_code == 200
    actor = Identity.objects.get()
    Profile.objects.filter(user_id=actor.user_id).update(last_workspace_id=workspace.pk)
    member = WorkspaceMember.objects.create(member=actor.user, workspace=workspace)
    assert web.get(SESSION).json()["state"] == "active"
    WorkspaceMember.objects.filter(pk=member.pk).update(deleted_at=timezone.now())
    assert web.get(SESSION).json()["state"] == "waiting"
    for url in ("/api/workspaces/", "/api/users/me/workspaces/"):
        assert web.get(url).json() == []
    data = web.get("/api/users/me/settings/").json()["workspace"]
    assert data["last_workspace_id"] is None and data["fallback_workspace_id"] is None


@pytest.mark.parametrize("slug", ["login", "logout", "sign-out"])
def test_workspace_with_login_slug(web, slug, workspace):
    assert write(web).status_code == 200
    workspace.slug = slug
    workspace.save()
    WorkspaceMember.objects.create(member=Identity.objects.get().user, workspace=workspace)
    target = {"state": "active", "redirect_to": f"/{slug}/projects"}
    assert web.get(SESSION).json() == target
    assert write(web).json() == target
    for path in ("/god-mode", "/admin", "//example.org", f"/{slug}", f"/{slug}/projects"):
        assert web.get(SESSION, {"next_path": path}).json() == target


def test_signout_retry_and_expiry(web):
    path = "/auth/sign-out/"
    assert write(web).status_code == 200
    session = web.session
    session["sso_deadline"] = 1
    session.save()
    assert write(web, path, {}).status_code == 204
    assert not Session.objects.filter(pk=session.session_key).exists()
    web.cookies["session-id"] = session.session_key
    assert write(web, path, {}).status_code == 204
    assert web.post(path).status_code == 403
    assert write(web, path, {}, HTTP_ORIGIN="https://bad.example").status_code == 403
    assert write(web, path, {}, HTTP_CF_ACCESS_JWT_ASSERTION="").status_code == 401
    assert write(web, path, {}).status_code == 204


def test_signout_protects_unrelated_session(web, signed, accounts):
    from plane.authentication.utils.login import ADMIN_SESSION_KEY

    login(web, signed, accounts[0])
    key = web.session.session_key
    assert write(web, "/auth/sign-out/", {}, HTTP_CF_ACCESS_JWT_ASSERTION=signed()).status_code == 401
    assert Session.objects.filter(pk=key).exists()
    assert web.get(SESSION).status_code == 200
    session = web.session
    session[ADMIN_SESSION_KEY] = True
    session.save()
    assert write(web, "/auth/sign-out/", {}).status_code == 401
    assert Session.objects.filter(pk=key).exists()


def test_restore_project_http(web, signed, accounts, project_scope):
    from plane.db.models import ProjectMember

    login(web, signed, accounts[0])
    base = f"/api/workspaces/{project_scope.slug}/projects/{project_scope.project_id}/"
    path = base + "archive/"
    assert write(web, path, {}).status_code == 200
    assert web.get(base).status_code == 404
    assert write(web, path, {}).status_code == 404
    membership = ProjectMember.objects.filter(project_id=project_scope.project_id, member=accounts[0].user)
    membership.update(is_active=False)
    assert write(web, path, {}, "delete").status_code == 403
    membership.update(is_active=True, role=5)
    WorkspaceMember.objects.filter(member=accounts[0].user).update(role=15)
    assert write(web, path, {}, "delete").status_code == 403
    membership.update(role=20)
    assert write(web, path, {}, "delete").status_code == 204
    assert write(web, path, {}).status_code == 200


def test_display_name_only(web, workspace):
    assert write(web).status_code == 200
    actor = Identity.objects.get()
    path = "/api/users/me/"
    change = {"display_name": "Mai"}
    assert write(web, path, change, "patch").status_code == 403
    membership = WorkspaceMember.objects.create(member=actor.user, workspace=workspace)
    response = write(web, path, change, "patch")
    assert response.status_code == 200
    assert response.json()["display_name"] == "Mai"
    for data in (
        {},
        {"display_name": " "},
        {"display_name": 12},
        {"display_name": "x" * 51},
        {"display_name": "<x>"},
        {"display_name": "Unsafe", "email": "b@corp.example"},
        {"is_superuser": True},
    ):
        assert write(web, path, data, "patch").status_code == 400
    WorkspaceMember.objects.filter(pk=membership.pk).update(is_active=False)
    assert write(web, path, {"display_name": "New"}, "patch").status_code == 403
    actor.user.refresh_from_db()
    assert actor.user.display_name == "Mai" and actor.user.email == "a@corp.example"
