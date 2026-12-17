# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from uuid import uuid4

import pytest
from django.db import connections, transaction

from plane.company_sso.config import SSOConfig
from plane.company_sso.errors import SSOError
from plane.company_sso.invitations import InvitationService
from plane.company_sso.models import CloseReason, Identity
from plane.company_sso.scopes import Scope
from plane.db.models import Project, ProjectMember, ProjectUserProperty, User, Workspace, WorkspaceMember

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def service(env):
    return InvitationService(SSOConfig.from_env(env))


@pytest.fixture
def accounts(service):
    return [
        Identity.objects.create(
            user=User.objects.create(username=name, email=f"{name}@corp.example"),
            tenant_id=service.config.entra_tenant_id,
            object_id=uuid4(),
        )
        for name in ("admin", "a")
    ]


@pytest.fixture
def scope(workspace, accounts):
    WorkspaceMember.objects.update_or_create(workspace=workspace, member=accounts[0].user, defaults={"role": 20})
    return Scope(workspace_id=workspace.pk, slug=workspace.slug)


def issue(service, accounts, scope, role=5):
    return service.issue(accounts[0], scope, [{"email": " A@corp.example ", "role": role}])[0]


@pytest.fixture
def invite(service, accounts, scope):
    return issue(service, accounts, scope, role=15)


@pytest.fixture
def project_scope(accounts, scope, workspace):
    project = Project.objects.create(name="Project", identifier="EX", workspace=workspace)
    ProjectMember.objects.update_or_create(project=project, member=accounts[0].user, defaults={"role": 20})
    return replace(scope, project_id=project.pk)


def active_roles(accounts, scope):
    return list(
        WorkspaceMember.objects.filter(
            workspace_id=scope.workspace_id, member_id=accounts[1].user_id, is_active=True
        ).values_list("role", flat=True)
    )


def race(*actions):
    start = Barrier(len(actions))

    def run(action):
        try:
            start.wait(timeout=10)
            action()
            return 204
        except SSOError as error:
            assert error.code == "INVITE_UNAVAILABLE"
            return error.status
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=len(actions)) as executor:
        return list(executor.map(run, actions))


def test_accept_once(service, accounts, scope, invite):
    other = Workspace.objects.create(name="Other", slug="other", owner=accounts[0].user)
    WorkspaceMember.objects.update_or_create(workspace=other, member=accounts[0].user, defaults={"role": 20})
    other_invite = issue(service, accounts, Scope(other.pk, other.slug))

    def accept():
        service.accept(accounts[1], invite.pk, invite.revision)

    assert race(accept, accept).count(204) == 1
    assert active_roles(accounts, scope) == [15]
    other_invite.refresh_from_db()
    assert other_invite.closed_at is None


@pytest.mark.parametrize(
    ("scenario", "code"),
    [
        ("wrong_recipient", "INVITE_UNAVAILABLE"),
        ("missing_revision", "INVALID_REQUEST"),
        ("changed", "INVITE_CHANGED"),
        ("lost_admin", "INVITE_UNAVAILABLE"),
        ("old_project_access", "INVITE_UNAVAILABLE"),
    ],
)
def test_refusal(service, accounts, scope, invite, scenario, code, project_scope):
    actor, revision = accounts[1], invite.revision
    if scenario == "wrong_recipient":
        actor = accounts[0]
    elif scenario == "missing_revision":
        revision = None
    elif scenario == "changed":
        service.revise(accounts[0], invite.pk, invite.revision, 5)
    elif scenario == "lost_admin":
        WorkspaceMember.objects.filter(workspace_id=scope.workspace_id, member=accounts[0].user).update(role=15)
    else:
        ProjectMember.objects.create(project_id=project_scope.project_id, member=actor.user, role=15)
    with pytest.raises(SSOError, match=code):
        service.accept(actor, invite.pk, revision)
    assert active_roles(accounts, scope) == []
    invite.refresh_from_db()
    assert invite.closed_at is None


def test_accept_races_revoke(service, accounts, scope, invite):
    accepted, revoked = race(
        lambda: service.accept(accounts[1], invite.pk, invite.revision),
        lambda: service.revoke(accounts[0], invite.pk, scope=scope),
    )
    assert revoked == 204
    invite.refresh_from_db()
    if accepted == 204:
        assert invite.close_reason == CloseReason.ACCEPTED
        assert active_roles(accounts, scope) == [15]
    else:
        assert invite.close_reason == CloseReason.REVOKED
        assert active_roles(accounts, scope) == []


def test_closing_failure_rolls_back_grant(service, accounts, scope, invite, monkeypatch):
    def fail(*args):
        assert active_roles(accounts, scope) == [15]
        raise RuntimeError("close failed")

    monkeypatch.setattr(InvitationService, "_close", fail)
    with pytest.raises(RuntimeError, match="close failed"):
        service.accept(accounts[1], invite.pk, invite.revision)
    invite.refresh_from_db()
    assert active_roles(accounts, scope) == []
    assert invite.closed_at is None


def test_active_member_retains_role(service, accounts, scope, invite):
    WorkspaceMember.objects.create(workspace_id=scope.workspace_id, member=accounts[1].user, role=5)
    service.accept(accounts[1], invite.pk, invite.revision)
    assert active_roles(accounts, scope) == [5]
    invite.refresh_from_db()
    assert invite.close_reason == CloseReason.ALREADY_MEMBER


def test_only_new_invitation_can_reactivate(service, accounts, scope, invite):
    membership = WorkspaceMember.objects.create(
        workspace_id=scope.workspace_id, member=accounts[1].user, role=5, is_active=False
    )
    with pytest.raises(SSOError, match="INVITE_UNAVAILABLE"):
        service.accept(accounts[1], invite.pk, invite.revision)
    service.revoke(accounts[0], invite.pk, scope=scope)
    newer = issue(service, accounts, scope, role=15)
    service.accept(accounts[1], newer.pk, newer.revision)
    membership.refresh_from_db()
    assert membership.is_active
    assert membership.role == 15


def test_project_invitee_lost_workspace(service, accounts, project_scope):
    membership = WorkspaceMember.objects.create(
        workspace_id=project_scope.workspace_id, member=accounts[1].user, role=15
    )
    invitation = issue(service, accounts, project_scope, role=15)
    membership.is_active = False
    membership.save()
    with pytest.raises(SSOError, match="INVITE_UNAVAILABLE"):
        service.accept(accounts[1], invitation.pk, invitation.revision)
    assert active_roles(accounts, project_scope) == []
    assert not ProjectMember.objects.filter(project_id=project_scope.project_id, member=accounts[1].user).exists()


def test_direct_project_grant_closes_invite_without_workspace_change(service, accounts, project_scope):
    WorkspaceMember.objects.create(workspace_id=project_scope.workspace_id, member=accounts[1].user, role=15)
    invitation = issue(service, accounts, project_scope, role=5)
    service.grant_project(accounts[0], accounts[1], project_scope, 20)
    assert ProjectMember.objects.get(project_id=project_scope.project_id, member=accounts[1].user).role == 20
    assert active_roles(accounts, project_scope) == [15]
    invitation.refresh_from_db()
    assert invitation.close_reason == CloseReason.ALREADY_MEMBER


def test_project_acceptance_preserves_existing_project_settings(service, accounts, project_scope):
    WorkspaceMember.objects.create(workspace_id=project_scope.workspace_id, member=accounts[1].user, role=15)
    properties = ProjectUserProperty.objects.create(
        workspace_id=project_scope.workspace_id, project_id=project_scope.project_id, user=accounts[1].user
    )
    invitation = issue(service, accounts, project_scope, role=5)
    service.accept(accounts[1], invitation.pk, invitation.revision)
    assert ProjectMember.objects.get(project_id=project_scope.project_id, member=accounts[1].user).role == 5
    assert (
        ProjectUserProperty.objects.get(project_id=project_scope.project_id, user=accounts[1].user).pk == properties.pk
    )
    assert active_roles(accounts, project_scope) == [15]


def test_cache_is_invalidated_after_commit(service, accounts, scope, invite, monkeypatch):
    observed = []

    def invalidate(target):
        observed.append((target, active_roles(accounts, scope)))

    monkeypatch.setattr("plane.company_sso.memberships._invalidate_membership_cache", invalidate)
    with transaction.atomic():
        service.accept(accounts[1], invite.pk, invite.revision)
        assert observed == []
    assert observed == [(scope, [15])]


@pytest.mark.parametrize("grant", ["invitation", "direct"])
@pytest.mark.parametrize("settings", ["missing", "deleted", "active"])
def test_project_reactivation_ensures_settings(service, accounts, project_scope, grant, settings):
    workspace = WorkspaceMember.objects.create(
        workspace_id=project_scope.workspace_id, member=accounts[1].user, role=15
    )
    membership = ProjectMember.objects.create(
        project_id=project_scope.project_id, member=accounts[1].user, role=15, is_active=False
    )
    properties = ProjectUserProperty.objects.filter(project_id=project_scope.project_id, user=accounts[1].user)
    saved_id = properties.get().pk
    properties.update(sort_order=123)
    if settings != "active":
        properties.delete(soft=settings == "deleted")

    if grant == "invitation":
        invitation = issue(service, accounts, project_scope, role=5)
        service.accept(accounts[1], invitation.pk, invitation.revision)
    else:
        service.grant_project(accounts[0], accounts[1], project_scope, 5)

    membership.refresh_from_db()
    assert (membership.is_active, membership.role) == (True, 5)
    workspace.refresh_from_db()
    assert (workspace.is_active, workspace.role) == (True, 15)
    current = properties.get()
    if settings == "active":
        assert (current.pk, current.sort_order) == (saved_id, 123)
    else:
        assert current.pk != saved_id


def test_project_acceptance_rechecks_changed_workspace_role(service, accounts, project_scope):
    workspace = WorkspaceMember.objects.create(
        workspace_id=project_scope.workspace_id, member=accounts[1].user, role=15
    )
    invitation = issue(service, accounts, project_scope, role=20)
    workspace.role = 5
    workspace.save(update_fields=["role", "updated_at"])

    with pytest.raises(SSOError, match="INVITE_UNAVAILABLE"):
        service.accept(accounts[1], invitation.pk, invitation.revision)

    assert not ProjectMember.objects.filter(project_id=project_scope.project_id, member=accounts[1].user).exists()
    invitation.refresh_from_db()
    assert invitation.closed_at is None
