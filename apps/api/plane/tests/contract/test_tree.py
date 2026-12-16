# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import unicodedata

import pytest

from plane.db.models import IssueType, WorkspaceMember

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("mock_celery", "mock_redis")]


def test_catalog(workspace, session_client):
    client = session_client
    url = f"/api/workspaces/{workspace.slug}/work-item-types/"
    response = client.get(url)
    assert response.status_code == 200
    items = response.json()["items"]
    assert [item["name"] for item in items] == ["Mục tiêu", "Kế hoạch", "Công việc"]
    assert [item["is_default"] for item in items] == [False, False, True]
    payload = {"name": "  " + unicodedata.normalize("NFD", "KẾ HOẠCH"), "logo_props": items[1]["logo_props"]}
    assert client.post(url, payload, format="json").status_code == 409
    payload.update(name="  Đề xuất ", is_default=True)
    response = client.post(url, payload, format="json")
    assert response.status_code == 201
    item = response.json()
    assert item["name"] == "Đề xuất"
    assert IssueType.objects.get(workspace=workspace, is_default=True).name == "Đề xuất"
    path = f"{url}{item['id']}/"
    edit = {"name": "Kiến nghị", "updated_at": item["updated_at"]}
    assert client.patch(path, edit, format="json").status_code == 200
    assert client.patch(path, edit, format="json").status_code == 409
    assert client.post(url, {"name": " ", "logo_props": {}}, format="json").status_code == 400


def test_catalog_permissions(workspace, session_client):
    url = f"/api/workspaces/{workspace.slug}/work-item-types/"
    WorkspaceMember.objects.filter(workspace=workspace).update(role=15)
    assert session_client.post(url, {}, format="json").status_code == 403
    assert "description" not in session_client.get(url).json()["items"][0]
    WorkspaceMember.objects.filter(workspace=workspace).update(is_active=False)
    assert session_client.get(url).status_code == 403


def test_catalog_seed(workspace):
    from plane.utils.work_item_types import ensure_types

    ids = set(IssueType.objects.filter(workspace=workspace).values_list("id", flat=True))
    ensure_types(workspace)
    assert len(ids) == 3
    assert set(IssueType.objects.filter(workspace=workspace).values_list("id", flat=True)) == ids


def test_catalog_preflight(workspace, monkeypatch):
    from importlib import import_module
    from django.apps import apps

    migration = import_module("plane.db.migrations.0126_work_item_tree")
    monkeypatch.delenv("PLANE_CONFIRMED_TYPE_DIGEST", raising=False)
    with pytest.raises(RuntimeError, match="legacy"):
        migration.preflight(apps, None)
    assert workspace.issue_types.count() == 3
