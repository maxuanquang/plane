# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from uuid import UUID, uuid4
from urllib.parse import urlsplit

from django.test import Client

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from plane.company_sso.identity import IdentityService
from plane.company_sso.sessions import bind_session
from plane.settings.storage import S3Storage
from plane.db.models import FileAsset, Issue, Page, Project, ProjectPage, ProjectMember, WorkspaceMember
from plane.db.models.project import ProjectNetwork

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def actor(clock, settings, service, monkeypatch, verifier, signed, csrf_client):
    settings.SSO_CONFIG = service.config
    settings.SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    clock.now = timezone.now().timestamp()
    monkeypatch.setattr("plane.company_sso.guard.AccessVerifier", lambda config: verifier)
    token = signed(email="personal@corp.example")
    csrf_client.defaults.update(
        HTTP_CF_ACCESS_JWT_ASSERTION=token,
        HTTP_USER_AGENT="test",
        HTTP_HOST=urlsplit(service.config.web_url).netloc,
        HTTP_X_FORWARDED_PROTO="https",
        HTTP_ORIGIN=service.config.web_url,
    )
    principal = verifier.verify(token)
    actor = IdentityService.resolve(principal)
    csrf_client.force_login(actor.user)
    session = csrf_client.session
    bind_session(session, actor, principal)
    session.save()
    csrf_client.defaults["HTTP_X_CSRFTOKEN"] = csrf_client.get("/auth/get-csrf-token/").json()["csrf_token"]
    return actor


def start(client, path, **extra):
    data = {"type": "image/png", "name": "a.png", "size": 3, **extra}
    response = client.post(path, data, content_type="application/json")
    assert response.status_code == 200, response.content
    result = response.json()
    upload = result["upload_data"]
    assert upload["url"].startswith("/api/company-sso/v1/") and upload["fields"] == {}
    return result["asset_url"], upload["url"], path + result["asset_id"] + "/"


def upload(client, url, data=b"png", **headers):
    return client.post(url, {"file": SimpleUploadedFile("a.png", data)}, **headers)


@pytest.fixture
def second_actor(actor, signed, verifier):
    token = signed(
        email="outside@corp.example", custom={"identity": {"tid": str(actor.tenant_id), "oid": str(uuid4())}}
    )
    principal = verifier.verify(token)
    other = IdentityService.resolve(principal)
    outsider = Client(enforce_csrf_checks=True, HTTP_CF_ACCESS_JWT_ASSERTION=token, HTTP_USER_AGENT="test")
    outsider.force_login(other.user)
    session = outsider.session
    bind_session(session, other, principal)
    session.save()
    assert outsider.get("/api/users/me/").status_code == 200
    return other, outsider


def test_personal(actor, csrf_client, second_actor, settings, workspace):
    WorkspaceMember.objects.create(workspace=workspace, member=actor.user)
    path = "/api/assets/v2/user-assets/"
    url, target, complete = start(csrf_client, path, entity_type="USER_AVATAR")
    assert csrf_client.patch(complete).status_code == 403
    assert upload(csrf_client, target, HTTP_X_CSRFTOKEN="").status_code == 403
    assert upload(csrf_client, target, b"large").status_code == 413
    assert upload(csrf_client, target).status_code == 204
    assert csrf_client.patch(complete).status_code == 204
    assert upload(csrf_client, target).status_code == 403
    asset = FileAsset.objects.get(user=actor.user)
    signed_url = urlsplit(S3Storage().generate_presigned_url(asset.asset.name))
    assert signed_url.query
    response = csrf_client.get(url + "?" + signed_url.query)
    assert response.status_code == 200 and b"".join(response.streaming_content) == b"png"
    assert response.headers["Cache-Control"] == "private, no-store"
    _, outsider = second_actor
    assert outsider.get(url + "?" + signed_url.query).status_code in (403, 404)
    assert outsider.get(signed_url.path).status_code in (403, 404)
    settings.FILE_SIZE_LIMIT = 2
    assert (
        csrf_client.post(path, {"size": 3, "entity_type": "USER_AVATAR"}, content_type="application/json").status_code
        == 413
    )


def test_secret_project(actor, workspace, project_scope, accounts, csrf_client):
    project = project_scope.project_id
    assert Project.objects.filter(pk=project).update(network=ProjectNetwork.SECRET.value) == 1
    WorkspaceMember.objects.create(workspace=workspace, member=actor.user, role=15)
    path = f"/api/assets/v2/workspaces/{workspace.slug}/projects/{project}/"
    page = Page.objects.create(workspace=workspace, owned_by=actor.user)
    ProjectPage.objects.create(workspace=workspace, page=page, project_id=project)
    membership = ProjectMember.objects.create(workspace=workspace, member=actor.user, project_id=project, role=15)
    url, target, complete = start(csrf_client, path, entity_type="PAGE_DESCRIPTION", entity_identifier=str(page.pk))
    assert upload(csrf_client, target).status_code == 204
    membership.is_active = False
    membership.save()
    assert csrf_client.patch(complete).status_code == 403
    membership.is_active = True
    membership.save()
    assert csrf_client.patch(complete).status_code == 204
    assert csrf_client.get(url).status_code == 200
    page.access = 1
    page.owned_by = accounts[0].user
    page.save()
    assert csrf_client.get(url).status_code in (403, 404)
    page.access = 0
    page.save()
    membership.is_active = False
    membership.save()
    assert csrf_client.get(url).status_code in (403, 404)
    assert csrf_client.get(
        f"/api/assets/v2/workspaces/{workspace.slug}/download/{complete.split('/')[-2]}/"
    ).status_code in (403, 404)


def test_closed(actor, workspace, project_scope, csrf_client):
    for member in (False, True):
        if member:
            WorkspaceMember.objects.create(workspace=workspace, member=actor.user, role=20)
            ProjectMember.objects.create(
                workspace=workspace, member=actor.user, project_id=project_scope.project_id, role=20
            )
        for path in (
            "/spaces",
            "/spaces/x",
            "/api/public/",
            "/uploads/test?X-Amz-Expires=3600",
            f"/api/workspaces/{workspace.slug}/projects/{project_scope.project_id}/project-deploy-boards/",
        ):
            assert csrf_client.get(path).status_code in (403, 404)
            assert csrf_client.post(path).status_code in (403, 404)


def test_editor_binding(actor, workspace, project_scope, csrf_client, accounts):
    project = project_scope.project_id
    WorkspaceMember.objects.create(workspace=workspace, member=actor.user, role=15)
    ProjectMember.objects.create(workspace=workspace, member=actor.user, project_id=project, role=15)
    path = f"/api/assets/v2/workspaces/{workspace.slug}/projects/{project}/"
    url, target, complete = start(csrf_client, path, entity_type="ISSUE_DESCRIPTION", entity_identifier="")
    assert upload(csrf_client, target).status_code == 204
    assert csrf_client.patch(complete).status_code == 204
    issue = Issue.objects.create(workspace=workspace, project_id=project, name="Test")
    asset = FileAsset.objects.get(project_id=project)
    data = {"asset_ids": [str(asset.pk)]}
    assert csrf_client.post(path + f"{issue.pk}/bulk/", data, content_type="application/json").status_code == 204
    asset.refresh_from_db()
    assert asset.issue_id == issue.pk
    assert csrf_client.get(url).status_code == 200
    issue.delete()
    assert csrf_client.get(url).status_code in (403, 404)


def test_off(csrf_client, accounts):
    asset = FileAsset.objects.create(
        asset="example.png", user=accounts[0].user, entity_type="USER_AVATAR", is_uploaded=True
    )
    response = csrf_client.get(asset.asset_url)
    assert response.status_code == 302 and urlsplit(response.url).query
    assert csrf_client.post(f"/api/company-sso/v1/assets/{uuid4()}/").status_code == 404


def test_issue_draft_only_visible_to_creator(actor, second_actor, workspace, project_scope, csrf_client):
    other, client = second_actor
    project = project_scope.project_id
    for member in (actor, other):
        WorkspaceMember.objects.create(workspace=workspace, member=member.user, role=15)
        ProjectMember.objects.create(workspace=workspace, member=member.user, project_id=project, role=15)
    issue = Issue.objects.create(workspace=workspace, project_id=project, name="Private draft", is_draft=True)
    Issue.objects.filter(pk=issue.pk).update(created_by=actor.user)
    path = f"/api/assets/v2/workspaces/{workspace.slug}/projects/{project}/issues/{issue.pk}/attachments/"
    url, target, complete = start(csrf_client, path)
    assert upload(csrf_client, target).status_code == 204
    assert csrf_client.patch(complete).status_code == 204
    assert csrf_client.get(path).status_code == 200
    assert csrf_client.get(url).status_code == 200
    for endpoint in (url, path):
        assert client.get(endpoint).status_code in (403, 404)
    Issue.objects.filter(pk=issue.pk).update(is_draft=False)
    assert client.get(url).status_code == 200
    assert client.get(path).status_code == 200


def test_required_error_shape(actor, csrf_client, workspace):
    WorkspaceMember.objects.create(workspace=workspace, member=actor.user, role=15)
    response = csrf_client.post(
        f"/api/assets/v2/workspaces/{workspace.slug}/", {"entity_type": "invalid"}, content_type="application/json"
    )
    assert response.status_code == 400
    assert response.json() == {"code": "INVALID_REQUEST", "request_id": str(UUID(response.json()["request_id"]))}
    assert response.headers["Cache-Control"] == "private, no-store"


def test_off_error_shape(csrf_client, accounts, scope):
    csrf_client.force_login(accounts[0].user)
    csrf = csrf_client.get("/auth/get-csrf-token/").json()["csrf_token"]
    response = csrf_client.post(
        f"/api/assets/v2/workspaces/{scope.slug}/",
        {"entity_type": "invalid"},
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf,
    )
    assert response.status_code == 400
    assert response.json() == {"error": "Invalid entity type.", "status": False}


def test_waiting_cannot_write_personal_assets(actor, csrf_client, workspace):
    path = "/api/assets/v2/user-assets/"
    data = {"type": "image/png", "name": "a.png", "size": 3, "entity_type": "USER_AVATAR"}
    assert csrf_client.post(path, data, content_type="application/json").status_code == 403
    assert not FileAsset.objects.filter(user=actor.user).exists()
    member = WorkspaceMember.objects.create(workspace=workspace, member=actor.user)
    _, target, complete = start(csrf_client, path, entity_type="USER_AVATAR")
    membership = WorkspaceMember.objects.filter(pk=member.pk)
    membership.update(is_active=False)
    assert upload(csrf_client, target).status_code == 403
    membership.update(is_active=True)
    assert upload(csrf_client, target).status_code == 204
    membership.update(is_active=False)
    assert csrf_client.patch(complete).status_code == 403
    assert csrf_client.delete(complete).status_code == 403
    assert not FileAsset.objects.get(user=actor.user).is_uploaded
