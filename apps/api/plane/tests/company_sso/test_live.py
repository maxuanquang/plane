# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest

from plane.company_sso.sessions import EXPIRES_AT
from plane.db.models import Page, ProjectPage, ProjectMember, WorkspaceMember
from .test_assets import actor  # noqa: F401

pytestmark = pytest.mark.django_db(transaction=True)


def test_live(actor, workspace, project_scope, csrf_client, clock):  # noqa: F811
    project = project_scope.project_id
    page = Page.objects.create(workspace=workspace, owned_by=actor.user)
    ProjectPage.objects.create(workspace=workspace, page=page, project_id=project)
    ProjectMember.objects.create(workspace=workspace, member=actor.user, project_id=project, role=15)
    url = f"/api/workspaces/{workspace.slug}/pages/{page.pk}/live-access/?action=view"
    assert csrf_client.get(url).status_code == 403
    WorkspaceMember.objects.create(workspace=workspace, member=actor.user, role=15)
    for seconds in (30, 600):
        session = csrf_client.session
        session[EXPIRES_AT] = int(clock.now) + seconds
        session.save()
        response = csrf_client.get(url)
        assert response.json() == {
            "user_id": str(actor.user_id),
            "project_id": str(project),
            "read_only": False,
            "effective_until": int(clock.now) + min(seconds, 300),
        }
    assert csrf_client.post(url, HTTP_X_CSRFTOKEN="").status_code == 403
    assert csrf_client.post(url).json() == response.json()
    path = f"/api/workspaces/{workspace.slug}/projects/{project}/pages/{page.pk}/"
    assert csrf_client.patch(path, {"name": "Live"}, content_type="application/json").status_code == 200
    payload = {
        "name": "New title",
        "description_binary": (
            "AQOQj+TZDQAHAQdkZWZhdWx0AwlwYXJhZ3JhcGgHAJCP5NkNAAYEAJCP5NkNASd"
            "Cb2R5IHNhdmVkIGJlZm9yZSB0aXRsZXMgbW92ZWQgaW50byBZanMA"
        ),
        "description_html": "<p></p>",
        "description_json": {"type": "doc"},
    }
    path += "description/"
    invalid = {**payload, "name": ["invalid"]}
    assert csrf_client.patch(path, invalid, content_type="application/json").status_code == 400
    page.refresh_from_db()
    assert page.name == "Live" and not page.description_binary
    assert csrf_client.patch(path, payload, content_type="application/json").status_code == 200
    page.refresh_from_db()
    assert page.name == "New title" and page.description_binary
