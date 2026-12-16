# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import unicodedata

import pytest

from plane.db.models import Issue, IssueType, WorkspaceMember, State, ProjectMember
from plane.tests.factories import ProjectFactory, WorkspaceFactory, UserFactory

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


@pytest.fixture
def sample(workspace, create_user, settings):
    settings.WEB_URL = "http://testserver"
    project = ProjectFactory(workspace=workspace, identifier="HR")
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    State.objects.create(project=project, name="Pending", group="unstarted", default=True)
    parent = Issue.objects.create(project=project, name="Plan")
    child = Issue.objects.create(project=project, name="Child", parent=parent)
    Issue.objects.filter(pk=child.id).update(created_by=create_user)
    return project, parent, child, f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/"


def test_tree(sample, session_client):
    project, parent, child, url = sample
    tree = url + "tree/"
    response = session_client.get(tree + "?sub_issue=false")
    assert response.status_code == 200
    nodes = {r["id"]: r["visible_parent_id"] for r in response.json()["nodes"]}
    assert nodes == {str(parent.id): None, str(child.id): str(parent.id)}
    row = session_client.post(tree + "rows/", {"ids": [str(child.id)]}, format="json").json()["items"][0]
    assert row["visible_parent_id"] == str(parent.id)
    assert row["visible_children_count"] == 0
    assert session_client.get(tree + "?search=Child").json()["nodes"] == [
        {"id": str(child.id), "visible_parent_id": None}
    ]
    assert session_client.post(tree + "rows/", {"ids": [str(child.id)] * 101}, format="json").status_code == 400


def test_guest(sample, session_client, create_user, workspace):
    project, parent, child, url = sample
    Issue.objects.filter(id=parent.id).update(created_by=UserFactory())
    ProjectMember.objects.filter(project=project).update(role=5)
    WorkspaceMember.objects.filter(workspace=workspace).update(role=5)
    tree = url + "tree/"
    assert session_client.get(tree).json()["nodes"] == [{"id": str(child.id), "visible_parent_id": None}]
    rows = session_client.post(tree + "rows/", {"ids": [str(parent.id), str(child.id)]}, format="json")
    assert rows.status_code == 200
    assert len(rows.json()["items"]) == 1
    assert str(parent.id) not in rows.content.decode()
    detail = session_client.get(f"{url}{child.id}/")
    assert detail.status_code == 200
    assert detail.json().get("parent_id") is None
    expanded = session_client.get(f"{url}{child.id}/?expand=parent")
    assert expanded.status_code == 200
    assert str(parent.pk) not in expanded.content.decode()
    for endpoint in [
        url,
        url + "list/?issues=" + str(child.pk),
        url + "list/?issues=" + str(child.pk) + "&expand=parent",
        url.replace("/issues/", "/v2/issues/"),
    ]:
        listed = session_client.get(endpoint)
        assert listed.status_code == 200
        assert str(parent.pk) not in listed.content.decode()
    forbidden = session_client.patch(
        f"{url}{child.pk}/", {"type_id": str(workspace.issue_types.first().pk)}, format="json"
    )
    assert forbidden.status_code == 403
    assert session_client.post(tree + "type/", {}, format="json").status_code == 403
    WorkspaceMember.objects.filter(workspace=workspace).update(is_active=False)
    assert session_client.get(tree).status_code == 403


def test_writes(sample, session_client, workspace):
    project, parent, child, url = sample
    kind = workspace.issue_types.get(name="Mục tiêu")
    foreign = WorkspaceFactory().issue_types.get(is_default=True)

    def patch(issue, **values):
        return session_client.patch(f"{url}{issue.id}/", values, format="json")

    assert patch(parent, parent_id=str(child.id)).status_code == 400
    assert patch(parent, type_id=str(foreign.id)).status_code == 400
    assert patch(parent, type_id=str(kind.id)).status_code == 204
    assert (
        session_client.post(
            f"{url}{child.id}/sub-issues/", {"sub_issue_ids": [str(parent.id)]}, format="json"
        ).status_code
        == 400
    )
    row = session_client.post(url, {"name": "New"}, format="json")
    assert row.status_code == 201
    assert Issue.objects.get(name="New").type.is_default
    assert patch(child, name="Renamed").status_code == 204
    child.refresh_from_db()
    assert child.type_id is None and child.parent_id == parent.id
    bulk = {"ids": [str(child.id), str(parent.id)], "type_id": str(kind.id)}
    assert session_client.post(url + "tree/type/", bulk, format="json").status_code == 200
    child.refresh_from_db()
    assert child.type_id == kind.id and child.parent_id == parent.id


@pytest.mark.parametrize("explicit", [True, False])
def test_draft_preserves_choice(sample, workspace, session_client, create_user, explicit):
    from plane.db.models import DraftIssue

    project, _, _, _ = sample
    choice = workspace.issue_types.get(name="Mục tiêu")
    draft = DraftIssue(name="Draft", project=project, workspace=workspace, type=choice if explicit else None)
    draft.save(created_by_id=create_user.id)
    other = workspace.issue_types.get(name="Kế hoạch")
    workspace.issue_types.update(is_default=False)
    other.is_default = True
    other.save()
    response = session_client.post(
        f"/api/workspaces/{workspace.slug}/draft-to-issue/{draft.id}/", {"name": "Published"}, format="json"
    )
    assert response.status_code == 201
    assert Issue.objects.get(name="Published").type_id == (choice.id if explicit else other.id)


def test_sort_and_batch_scope(sample, session_client, workspace):
    from uuid import uuid4

    project, parent, child, url = sample
    for order, first in [("sub_issues_count", child), ("-sub_issues_count", parent)]:
        nodes = session_client.get(url + "tree/?order_by=" + order).json()["nodes"]
        assert nodes[0]["id"] == str(first.id)
    result = session_client.post(
        url + "tree/type/",
        {"type_id": str(workspace.issue_types.first().id), "ids": [str(child.id), str(uuid4())]},
        format="json",
    )
    assert result.status_code == 403
    assert Issue.objects.get(id=child.id).type_id is None


@pytest.mark.django_db(transaction=True)
def test_concurrent_changes(sample, workspace, create_user):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import connections
    from rest_framework.test import APIClient

    project, a, b, url = sample
    Issue.objects.filter(id=b.pk).update(parent=None)

    def race(first, second):
        barrier = Barrier(2)

        def send(change):
            try:
                client = APIClient()
                client.force_authenticate(user=create_user)
                barrier.wait(timeout=10)
                return client.patch(*change, format="json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            return sorted(pool.map(send, [first, second]))

    pa, pb = f"{url}{a.id}/", f"{url}{b.id}/"
    assert race((pa, {"parent_id": str(b.id)}), (pb, {"parent_id": str(a.id)})) == [204, 400]
    Issue.objects.filter(project=project).update(parent=None)
    assert race((pa, {"parent_id": str(b.id)}), (pa, {"name": "Concurrent"})) == [204, 204]
    a.refresh_from_db()
    assert a.name == "Concurrent" and a.parent_id == b.id
    candidates = list(workspace.issue_types.filter(is_default=False))
    edits = [
        (
            f"/api/workspaces/{workspace.slug}/work-item-types/{item.id}/",
            {"is_default": True, "updated_at": item.updated_at.isoformat()},
        )
        for item in candidates
    ]
    assert race(*edits) == [200, 200]
    assert workspace.issue_types.filter(is_default=True).count() == 1


def test_recheck_write_after_lock(sample, session_client, workspace, monkeypatch):
    from plane.app.views.issue import tree

    project, parent, child, url = sample
    original = tree.lock_project

    def demote(pk):
        original(pk)
        ProjectMember.objects.filter(project=project).update(role=5)
        WorkspaceMember.objects.filter(workspace=workspace).update(role=5)

    monkeypatch.setattr(tree, "lock_project", demote)
    result = session_client.post(
        url + "tree/type/", {"ids": [str(child.pk)], "type_id": str(workspace.issue_types.first().id)}, format="json"
    )
    assert result.status_code == 403
    child.refresh_from_db()
    assert not child.type_id


def test_archived_parent_and_legacy_cycle(sample, session_client):
    from django.utils.timezone import now

    project, parent, child, url = sample
    target = Issue.objects.create(project=project, name="Old", archived_at=now().date())
    assert session_client.patch(f"{url}{child.id}/", {"parent_id": str(target.pk)}, format="json").status_code == 400
    Issue.objects.filter(pk=parent.pk).update(parent=child)
    assert session_client.post(url, {"name": "Loop", "parent_id": str(parent.pk)}, format="json").status_code == 400


def test_parent_history(sample, session_client, monkeypatch, django_capture_on_commit_callbacks):
    import json
    from plane.app.views.issue import sub_issue

    project, parent, child, url = sample
    root = Issue.objects.create(project=project, name="New")
    events = {}

    def record(**kw):
        events[kw["issue_id"]] = json.loads(kw["current_instance"])["parent"]

    monkeypatch.setattr(sub_issue.issue_activity, "delay", record)
    with django_capture_on_commit_callbacks(execute=True):
        response = session_client.post(
            f"{url}{root.pk}/sub-issues/", {"sub_issue_ids": [str(child.pk), str(parent.pk)]}, format="json"
        )
        assert response.status_code == 200
    assert events == {str(child.pk): str(parent.pk), str(parent.pk): None}


def test_archive_preserves_concurrent_type(sample, session_client, monkeypatch, workspace):
    project, parent, child, url = sample
    kind = workspace.issue_types.first()
    State.objects.filter(project=project).update(group="completed")
    original = Issue.save

    def changed(issue, *args, **kwargs):
        Issue.objects.filter(pk=issue.id).update(type=kind)
        return original(issue, *args, **kwargs)

    monkeypatch.setattr(Issue, "save", changed)
    assert session_client.post(f"{url}{child.pk}/archive/").status_code == 200
    child.refresh_from_db()
    assert child.type_id == kind.pk


def test_invalid_legacy_name(workspace):
    from importlib import import_module
    from django.apps import apps

    migration = import_module("plane.db.migrations.0126_work_item_tree")
    IssueType.objects.filter(id=workspace.issue_types.first().pk).update(name="  ")
    with pytest.raises(RuntimeError, match="invalid name"):
        migration.preflight(apps, None)


def test_integration_guest_parent(sample, create_user, workspace):
    from types import SimpleNamespace
    from plane.api.serializers.issue import IssueSerializer

    project, parent, child, _ = sample
    Issue.objects.filter(id=parent.id).update(created_by=UserFactory())
    ProjectMember.objects.filter(project=project).update(role=5)
    WorkspaceMember.objects.filter(workspace=workspace).update(role=5)
    for expand in [[], ["parent"]]:
        result = IssueSerializer(child, expand=expand, context={"request": SimpleNamespace(user=create_user)}).data
        assert str(parent.pk) not in str(result)


def test_tree_sort_links(sample, session_client):
    from plane.db.models import IssueLink

    project, a, b, url = sample
    Issue.objects.filter(pk=b.pk).update(parent=None)
    IssueLink.objects.create(issue=a, project=project, url="https://example.org")
    for order, first in [("link_count", b), ("-link_count", a)]:
        rows = session_client.get(url + "tree/?order_by=" + order).json()["nodes"]
        assert rows[0]["id"] == str(first.pk)
    for key in ["attachment_count", "estimate_point__key", "issue_cycle__cycle__name"]:
        for prefix in ["", "-"]:
            assert session_client.get(url + "tree/?order_by=" + prefix + key).status_code == 200


@pytest.mark.django_db(transaction=True)
def test_default_locked_until_insert(sample, workspace, session_client, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from django.db import transaction, connections, OperationalError
    from plane.db.models import Workspace
    from plane.utils import issue_tree
    from plane.db.models import DraftIssue

    project, _, _, _ = sample
    draft = DraftIssue(name="Draft", project=project, workspace=workspace)
    draft.save(created_by_id=workspace.owner_id)
    original = issue_tree.default_type

    def competing_change():
        try:
            with transaction.atomic():
                Workspace.objects.select_for_update(nowait=True).get(pk=workspace.pk)
                return False
        except OperationalError as e:
            return getattr(e.__cause__, "sqlstate", None) == "55P03"
        finally:
            connections.close_all()

    def checked(pk):
        default = original(pk)
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(competing_change).result(timeout=5)
        return default

    monkeypatch.setattr(issue_tree, "default_type", checked)
    response = session_client.post(
        f"/api/workspaces/{workspace.slug}/draft-to-issue/{draft.pk}/", {"name": "Published"}, format="json"
    )
    assert response.status_code == 201


def test_loss_of_membership_before_insert(sample, session_client, monkeypatch):
    from plane.utils import issue_tree

    project, _, _, url = sample
    original = issue_tree.lock_project

    def revoke(pk):
        original(pk)
        ProjectMember.objects.filter(project_id=pk).update(is_active=False)

    monkeypatch.setattr(issue_tree, "lock_project", revoke)
    assert session_client.post(url, {"name": "Should fail"}, format="json").status_code == 403
    assert not Issue.objects.filter(name="Should fail").exists()
