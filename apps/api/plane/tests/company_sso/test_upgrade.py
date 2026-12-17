# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
from io import StringIO
from uuid import uuid4

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command, CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.urls import get_resolver, path
from django.utils import timezone

from plane.company_sso.config import SSOConfig
from plane.company_sso.management.commands.sso_preflight import preflight, route_digest
from plane.db.models import WorkspaceMemberInvite, User, DeployBoard
from plane.license.models import Instance, InstanceAdmin

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def release(settings, service, monkeypatch, env, accounts):
    settings.SSO_CONFIG = service.config
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    for component in ("API", "WORKER", "LIVE", "PROXY"):
        monkeypatch.setenv(f"SSO_{component}_MODE", "required")
    monkeypatch.setenv("SSO_EXPECTED_MODE", "required")
    monkeypatch.setenv("SSO_LIVE_WEB_URL", env["WEB_URL"])
    monkeypatch.setenv("SSO_LIVE_SESSION_COOKIE_NAME", settings.SESSION_COOKIE_NAME)
    monkeypatch.setenv("SSO_MAIL_REVIEW", "required")
    instance = Instance.objects.create(instance_id="test", last_checked_at=timezone.now())
    accounts[0].user.set_password("example-password")
    accounts[0].user.save(update_fields=["password"])
    return InstanceAdmin.objects.create(user=accounts[0].user, instance=instance)


def test_upgrade_preserves_application_data():
    executor = MigrationExecutor(connection)
    leaves = executor.loader.graph.leaf_nodes()
    old = ("db", "0126_work_item_tree")
    try:
        executor.migrate([("company_sso", None)])
        apps = MigrationExecutor(connection).loader.project_state([old]).apps

        def rows(name):
            return apps.get_model("db", name)._base_manager

        user = rows("User").create(username="member", email="member@corp.example")
        ws = rows("Workspace").create(name="Test", slug="test", owner=user)
        project = rows("Project").create(name="Project", identifier="T", workspace=ws)
        rows("ProjectMember").create(member=user, workspace=ws, project=project, role=15)
        kind = rows("IssueType").create(workspace=ws, name="task")
        fields = dict(project=project, workspace=ws, type=kind)
        parent = rows("Issue").create(name="Parent", **fields)
        rows("Issue").create(name="Child", parent=parent, sequence_id=2, **fields)

        def snapshot():
            return [
                list(rows(name).order_by("id").values_list(*columns.split()))
                for name, columns in [
                    ("User", "id"),
                    ("Workspace", "id owner_id"),
                    ("Project", "id workspace_id"),
                    ("ProjectMember", "id member_id project_id role"),
                    ("Issue", "id parent_id type_id"),
                    ("IssueType", "id name"),
                ]
            ]

        before = snapshot()
    finally:
        MigrationExecutor(connection).migrate(leaves)
    assert before == snapshot()
    assert "orphan_members" in preflight("required")


def test_release(release, monkeypatch):
    assert preflight("required") == [], route_digest()
    for name in (
        "MODE",
        "EXPECTED_MODE",
        "API_MODE",
        "WORKER_MODE",
        "LIVE_MODE",
        "PROXY_MODE",
        "MAIL_REVIEW",
        "LIVE_WEB_URL",
        "LIVE_SESSION_COOKIE_NAME",
    ):
        with monkeypatch.context() as patch:
            patch.delenv("SSO_" + name)
            assert preflight("required")
            patch.setenv("SSO_" + name, "off")
            assert preflight("required")
    resolver = get_resolver()
    monkeypatch.setattr(resolver, "url_patterns", [*resolver.url_patterns, path("extra/", lambda request: None)])
    assert "routes_changed" in preflight("required")
    with pytest.raises(CommandError):
        call_command("sso_preflight", expected_mode="required")


def test_data_errors(release, workspace, create_user):
    release.user = create_user
    release.save()
    workspace.slug = "auth"
    workspace.save()
    User.objects.filter(pk=create_user.pk).update(email=" A@corp.example ")
    DeployBoard.objects.create(workspace=workspace)
    WorkspaceMemberInvite.objects.create(workspace=workspace, accepted=True, email="old@example.test")
    assert {"duplicate_emails", "unlinked_admins", "legacy_invitations", "reserved_slugs", "published_spaces"} <= set(
        preflight("required")
    )


@pytest.mark.parametrize("source", ["legacy", "sso"])
def test_preview_and_changed_set(source, invite, workspace):
    legacy = WorkspaceMemberInvite.objects.create(workspace=workspace, email="old@example.test", accepted=True, role=15)

    def preview():
        return json.loads(call_command("sso_close_invitations", source=source, operator_id=operator, stdout=StringIO()))

    operator = uuid4()
    result = preview()
    assert result["count"] == 1
    invite.refresh_from_db()
    assert invite.closed_at is None and WorkspaceMemberInvite.objects.filter(pk=legacy.pk).exists()
    target = legacy if source == "legacy" else invite
    target.role = 5
    target.save()

    def apply(result):
        call_command(
            "sso_close_invitations",
            source=source,
            operator_id=operator,
            request_id=result["request_id"],
            expected=result["expected"],
            apply=True,
            stdout=StringIO(),
        )

    with pytest.raises(CommandError):
        apply(result)
    apply(preview())
    assert preview()["count"] == 0
    invite.refresh_from_db()
    assert (invite.close_reason == "revoked") == (source == "sso")
    assert WorkspaceMemberInvite.objects.filter(pk=legacy.pk).exists() == (source == "sso")


def test_missing_admin(release):
    release.delete()
    assert "missing_admin" in preflight("required")


def test_off_with_pending_sso_invites(settings, monkeypatch, invite):
    settings.SSO_CONFIG = SSOConfig("off")
    for field in ("MODE", "EXPECTED_MODE", "API_MODE", "WORKER_MODE", "LIVE_MODE", "PROXY_MODE", "MAIL_REVIEW"):
        monkeypatch.setenv("SSO_" + field, "off")
    assert preflight("off") == ["sso_invitations"]
    invite.closed_at = timezone.now()
    invite.close_reason = "revoked"
    invite.save()
    assert preflight("off") == []


def test_release_mode_must_be_explicit(env):
    assert SSOConfig.from_env({}).mode == "off"
    for values in (
        {"SSO_EXPECTED_MODE": "off"},
        dict(env, SSO_EXPECTED_MODE="off"),
        {"SSO_MODE": "off", "SSO_EXPECTED_MODE": "required"},
    ):
        with pytest.raises(ImproperlyConfigured):
            SSOConfig.from_env(values)


@pytest.mark.parametrize("password", ["", "!unusable", "invalid"])
def test_preflight_requires_password(release, password):
    User.objects.filter(pk=release.user_id).update(password=password)
    assert "missing_admin" in preflight("required")
