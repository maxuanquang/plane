# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from dataclasses import replace
from uuid import uuid4

import pytest
from django.utils import timezone

from plane.company_sso.config import SSOConfig
from plane.company_sso.errors import SSOError
from plane.company_sso.invitations import InvitationService
from plane.company_sso.models import CloseReason, Identity, Invitation
from plane.company_sso.scopes import Scope
from plane.db.models import Project, ProjectMember, User, Workspace, WorkspaceMember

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


@pytest.mark.parametrize(
    ("extra", "code"),
    [
        ({"email": "a@corp.example", "role": 20}, "INVALID_REQUEST"),
        ({"email": "unknown@corp.example", "role": 5}, "LINK_REQUIRED"),
        ({"email": "unknown@corp.example", "role": True}, "INVALID_REQUEST"),
    ],
)
def test_batch_is_atomic(service, accounts, scope, extra, code):
    with pytest.raises(SSOError, match=code):
        service.issue(accounts[0], scope, [{"email": "A@corp.example", "role": 5}, extra])
    assert not Invitation.objects.exists()


def test_requires_admin(service, accounts, scope):
    WorkspaceMember.objects.filter(workspace_id=scope.workspace_id, member=accounts[0].user).update(role=15)
    with pytest.raises(SSOError, match="ACCESS_DENIED"):
        issue(service, accounts, scope)


def test_scope_must_match_slug_and_project_workspace(service, accounts, scope):
    outside = Workspace.objects.create(name="Other", slug="other", owner=accounts[0].user)
    project = Project.objects.create(name="Other", identifier="OTHER", workspace=outside)
    for invalid_scope in (replace(scope, slug="wrong"), replace(scope, project_id=project.pk)):
        with pytest.raises(SSOError, match="NOT_FOUND"):
            issue(service, accounts, invalid_scope)


def test_revision_preserves_expiry_and_expired_invite_can_be_replaced(service, accounts, scope, monkeypatch):
    invite = issue(service, accounts, scope)
    revised = service.revise(accounts[0], invite.pk, 1, 15)
    assert (revised.role, revised.revision, revised.expires_at) == (15, 2, invite.expires_at)
    with pytest.raises(SSOError, match="INVITE_CHANGED"):
        service.revise(accounts[0], invite.pk, 1, 5)
    monkeypatch.setattr(timezone, "now", lambda: invite.expires_at)
    assert not service.visible(accounts[1], None).exists()
    with pytest.raises(SSOError, match="INVITE_UNAVAILABLE"):
        service.revise(accounts[0], invite.pk, 2, 5)
    replacement = issue(service, accounts, scope)
    invite.refresh_from_db()
    assert invite.close_reason == CloseReason.EXPIRED
    assert replacement.pk != invite.pk
    assert replacement.revision == 1


def test_project_invite_requires_parent_membership_and_matching_role(service, accounts, scope, workspace):
    project = Project.objects.create(name="Project", identifier="EX", workspace=workspace)
    project_scope = replace(scope, project_id=project.pk)
    with pytest.raises(SSOError, match="ACCESS_DENIED"):
        issue(service, accounts, project_scope)
    ProjectMember.objects.update_or_create(project=project, member=accounts[0].user, defaults={"role": 20})

    with pytest.raises(SSOError, match="INVITE_UNAVAILABLE"):
        issue(service, accounts, project_scope)
    recipient_member = WorkspaceMember.objects.create(workspace=workspace, member=accounts[1].user, role=5)
    with pytest.raises(SSOError, match="INVITE_UNAVAILABLE"):
        issue(service, accounts, project_scope, role=15)

    invitation = issue(service, accounts, project_scope)
    assert invitation.workspace_id is None
    assert invitation.project_id == project.pk
    assert list(service.visible(accounts[1], None)) == [invitation]
    assert list(service.visible(accounts[0], project_scope)) == [invitation]
    assert not service.visible(accounts[0], scope).exists()
    with pytest.raises(SSOError, match="INVALID_REQUEST"):
        service.revise(accounts[0], invitation.pk, 1, 15)
    with pytest.raises(SSOError, match="NOT_FOUND"):
        service.revoke(accounts[0], invitation.pk, scope=scope)

    recipient_member.is_active = False
    recipient_member.save(update_fields=["is_active"])
    assert not service.visible(accounts[1], None).exists()
    service.revoke(accounts[0], invitation.pk, scope=project_scope)
    invitation.refresh_from_db()
    assert invitation.close_reason == CloseReason.REVOKED


def test_workspace_invite_hidden_when_inviter_loses_authority(service, accounts, scope):
    invitation = issue(service, accounts, scope)
    assert list(service.visible(accounts[1], None)) == [invitation]
    WorkspaceMember.objects.filter(workspace_id=scope.workspace_id, member=accounts[0].user).update(role=15)
    assert not service.visible(accounts[1], None).exists()


@pytest.mark.parametrize("change", ["identity", "role", "slug", "project_parent"])
def test_management_queryset_rechecks_viewer_authority(service, accounts, scope, workspace, change):
    issuer, recipient = accounts
    viewer = Identity.objects.create(
        user=User.objects.create(username="viewer", email="viewer@corp.example"),
        tenant_id=issuer.tenant_id,
        object_id=uuid4(),
    )
    viewer_member = WorkspaceMember.objects.create(workspace=workspace, member=viewer.user, role=20)
    if change == "project_parent":
        project = Project.objects.create(name="Project", identifier="EX", workspace=workspace)
        scope = replace(scope, project_id=project.pk)
        WorkspaceMember.objects.create(workspace=workspace, member=recipient.user, role=5)
        for admin in (issuer, viewer):
            ProjectMember.objects.update_or_create(project=project, member=admin.user, defaults={"role": 20})
    invitation = issue(service, accounts, scope)
    assert list(service.visible(viewer, scope)) == [invitation]
    prebuilt = service.visible(viewer, scope)

    if change == "identity":
        Identity.objects.filter(pk=viewer.pk).update(disabled_at=timezone.now())
    elif change == "role":
        WorkspaceMember.objects.filter(pk=viewer_member.pk).update(role=15)
    elif change == "slug":
        Workspace.objects.filter(pk=workspace.pk).update(slug="renamed")
    else:
        WorkspaceMember.objects.filter(pk=viewer_member.pk).update(is_active=False)

    assert list(prebuilt) == []
