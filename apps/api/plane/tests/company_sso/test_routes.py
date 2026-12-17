# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest
from django.utils import timezone
from django.urls import resolve
from django.core.cache import cache

from plane.authentication.middleware.session import cookie_for
from plane.company_sso.identity import IdentityService
from plane.company_sso.routes import RouteKind, classify, route_kind
from plane.company_sso.sessions import bind_session, EXPIRES_AT
from plane.license.models import Instance, InstanceAdmin

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def client(clock, settings, service, monkeypatch, verifier, signed, csrf_client):
    settings.SSO_CONFIG = service.config
    clock.now = timezone.now().timestamp()
    monkeypatch.setattr("plane.company_sso.guard.AccessVerifier", lambda config: verifier)
    csrf_client.defaults["HTTP_CF_ACCESS_JWT_ASSERTION"] = signed()
    csrf_client.defaults["HTTP_USER_AGENT"] = "test"
    return csrf_client


@pytest.fixture
def actor(client, verifier, signed):
    principal = verifier.verify(signed())
    actor = IdentityService.resolve(principal)
    client.force_login(actor.user)
    session = client.session
    bind_session(session, actor, principal)
    session.save()
    return actor


def test_boundary(client):
    assert cookie_for("/api/workspaces/instances-team/projects/") == "session-id"
    assert cookie_for("/api/instances/admins/") == "admin-session-id"
    assert route_kind(resolve("/api/instances/admins/sign-in/"), "POST") == RouteKind.ADMIN_LOGIN
    assert route_kind(resolve("/api/instances/admins/sign-up/"), "POST") == RouteKind.DENY
    assert classify("api/new/", "GET", "plane.app.views.user.base.UserEndpoint", "retrieve") == RouteKind.DENY
    assert client.get("/").status_code == 200
    response = client.get("/api/instances/")
    assert response.json() == {
        "config": {"sso_required": True, "is_workspace_creation_disabled": True},
        "instance": {},
    }
    assert response.headers["Cache-Control"] == "private, no-store"
    assert client.get("/api/instances/", HTTP_CF_ACCESS_JWT_ASSERTION="").status_code == 401
    assert client.post("/api/workspaces/").status_code == 403
    for path in ("/api/users/api-tokens/", "/auth/sign-in/", "/api/users/me/workspaces/invitations/"):
        assert client.get(path).status_code == 403
    assert client.options("/api/users/me/").status_code == 403


def test_off(csrf_client):
    assert csrf_client.get("/auth/get-csrf-token/").status_code == 200


def test_guard(client, actor, signed):
    path = "/api/users/me/"
    assert client.get(path).status_code == 200
    assert client.head(path).status_code == 200
    assert client.get(path, HTTP_X_API_KEY="token").status_code == 403
    assert client.get(path, HTTP_CF_ACCESS_JWT_ASSERTION=signed() + "," + signed()).status_code == 401
    session = client.session
    session[EXPIRES_AT] = 1
    session.save()
    assert client.get(path).json()["code"] == "SESSION_EXPIRED"
    actor.session_version += 1
    actor.save()
    assert client.get(path).status_code == 401
    client.force_login(actor.user)
    assert client.get(path).status_code == 401


def test_membership(client, actor, workspace):
    from plane.db.models import Workspace, WorkspaceMember

    member = WorkspaceMember.objects.create(workspace=workspace, member=actor.user)
    other = Workspace.objects.create(name="Other", slug="other", owner=actor.user)
    WorkspaceMember.objects.update_or_create(workspace=other, member=actor.user, defaults={"role": 20})
    path = f"/api/workspaces/{workspace.slug}/labels/"
    key = f"{path}:{actor.user_id}"
    cache.set(key, {"data": "someone else", "status": 200})
    try:
        result = client.get(path)
        assert result.status_code == 200 and result.json() != "someone else"
        member.is_active = False
        member.save()
        assert client.get(path).status_code == 403
    finally:
        cache.delete(key)


def test_admin(client, actor, settings):
    instance = Instance.objects.first() or Instance.objects.create(last_checked_at=timezone.now())
    user = actor.user
    user.set_password("example-password")
    user.save()
    role = InstanceAdmin.objects.create(instance=instance, user=user)
    client.cookies["admin-session-id"] = client.cookies["session-id"].value
    assert client.get("/api/instances/admins/me/").status_code == 401
    path = "/api/instances/admins/sign-in/"
    data = {"email": user.email, "password": "example-password"}
    assert client.post(path, data).status_code == 403
    token = client.get("/auth/get-csrf-token/").json()["csrf_token"]
    settings.CSRF_TRUSTED_ORIGINS = [settings.SSO_CONFIG.web_url]
    headers = {"HTTP_ORIGIN": settings.SSO_CONFIG.web_url, "HTTP_X_CSRFTOKEN": token}
    assert client.post(path, data, HTTP_ORIGIN=settings.SSO_CONFIG.web_url).status_code == 403
    assert client.post(path, {**data, "email": "b@corp.example"}, **headers).status_code == 403
    assert client.post(path, data, **headers).status_code == 302
    assert client.get("/api/instances/admins/me/").status_code == 200
    client.cookies["session-id"] = client.cookies["admin-session-id"].value
    assert client.get("/api/users/me/").status_code == 401
    role.delete()
    assert client.get("/api/instances/admins/me/").status_code == 403


def test_resolver_inventory():
    from types import SimpleNamespace
    from django.urls import URLResolver, get_resolver
    from plane.company_sso.routes import POLICIES

    def walk(resolver, prefix=""):
        for entry in resolver.url_patterns:
            route = prefix + str(entry.pattern)
            if isinstance(entry, URLResolver):
                yield from walk(entry, route)
            else:
                yield SimpleNamespace(route=route, func=entry.callback)

    observed = set()
    for match in walk(get_resolver()):
        assert route_kind(match, "OPTIONS") == RouteKind.DENY
        assert route_kind(match, "GET") == route_kind(match, "HEAD")
        for method in ["GET", "POST", "PUT", "PATCH", "DELETE"]:
            result = route_kind(match, method)
            if result == RouteKind.DENY:
                continue
            target = getattr(match.func, "cls", getattr(match.func, "view_class", match.func))
            action = getattr(match.func, "actions", {}).get(method.lower())
            observed.add((match.route, method, f"{target.__module__}.{target.__qualname__}", action))
            assert not match.route.startswith(("api/v1/", "api/public/", "auth/spaces/"))
            if "invitations/" in match.route and "company-sso/" not in match.route:
                assert action == "create" and target.__name__ == "UserProjectInvitationsViewset"
    assert set(POLICIES) == observed


def test_email_change(client, actor, signed):
    result = client.get("/api/users/me/", HTTP_CF_ACCESS_JWT_ASSERTION=signed(email="changed@corp.example"))
    assert result.status_code == 409
    actor.refresh_from_db()
    assert actor.disabled_at is not None


def test_replica(client, rf):
    from plane.middleware.db_routing import ReadReplicaRoutingMiddleware
    from plane.utils.core.request_scope import should_use_read_replica

    def view():
        pass

    view.use_read_replica = True

    def check(request):
        middleware.process_view(request, view, (), {})
        assert not should_use_read_replica()

    middleware = ReadReplicaRoutingMiddleware(check)
    middleware(rf.get("/api/users/me/"))


def test_change_of_person(client, actor, signed):
    from uuid import uuid4

    token = signed(custom={"identity": {"tid": str(actor.tenant_id), "oid": str(uuid4())}})
    result = client.get("/api/users/me/", HTTP_CF_ACCESS_JWT_ASSERTION=token)
    assert result.json()["code"] == "IDENTITY_CHANGED"
    assert client.get("/api/users/me/").json()["code"] == "NO_SESSION"


def test_waiting_account(client, actor, workspace):
    assert client.session["sso_deadline"] > timezone.now().timestamp()
    for path in ("/api/workspaces/", "/api/users/me/workspaces/"):
        result = client.get(path)
        assert result.status_code == 200
        assert result.json() == []
