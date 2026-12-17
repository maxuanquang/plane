# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.core.management import call_command, CommandError
from django.db import connections

from plane.app.views.workspace.member import WorkSpaceMemberViewSet, WorkspaceMemberUserViewsEndpoint
from plane.app.views.project.member import ProjectMemberViewSet
from plane.app.views.project.invite import UserProjectInvitationsViewset
from plane.app.views.project.base import ProjectArchiveUnarchiveEndpoint
from plane.company_sso.models import Identity
from plane.db.models import WorkspaceMember, ProjectMember, Project
from .test_accept import issue

pytestmark = pytest.mark.django_db(transaction=True)


def request_for(identity, **data):
    return SimpleNamespace(user=identity.user, sso_identity=identity, data=data, method="POST", META={})


@pytest.fixture(autouse=True)
def required(settings, service):
    settings.SSO_CONFIG = service.config


@pytest.fixture
def manager(scope, service):
    from plane.db.models import User

    manager = Identity.objects.create(
        user=User.objects.create(username="boss", email="boss@corp.example"),
        tenant_id=service.config.entra_tenant_id,
        object_id=uuid4(),
    )
    WorkspaceMember.objects.create(workspace_id=scope.workspace_id, member=manager.user, role=20)
    return manager


def test_demotion_is_final_for_pending_invites(manager, accounts, scope, invite):
    pk = WorkspaceMember.objects.get(workspace_id=scope.workspace_id, member=accounts[0].user).pk
    for role in (15, 20):
        assert (
            WorkSpaceMemberViewSet().partial_update(request_for(manager, role=role), slug=scope.slug, pk=pk).status_code
            == 200
        )
    invite.refresh_from_db()
    assert invite.closed_at is not None


def test_reactivate_blocked(scope, accounts):
    with pytest.raises(CommandError, match="SSO"):
        call_command("reactivate_workspace_member", scope.slug, accounts[1].user.email)


def test_join_project(accounts, service, project_scope):
    scope = project_scope
    WorkspaceMember.objects.create(workspace_id=scope.workspace_id, member=accounts[1].user, role=15)
    invitation = issue(service, accounts, scope)
    response = UserProjectInvitationsViewset().create(
        request_for(accounts[1], project_ids=[str(scope.project_id)]), slug=scope.slug
    )
    assert response.status_code == 201
    assert ProjectMember.objects.get(project_id=scope.project_id, member=accounts[1].user).role == 15
    invitation.refresh_from_db()
    assert invitation.closed_at is not None


def test_direct_grant(accounts, project_scope):
    scope = project_scope

    def grant():
        return ProjectMemberViewSet().create(
            request_for(accounts[0], members=[{"member_id": str(accounts[1].user_id), "role": 15}]),
            slug=scope.slug,
            project_id=scope.project_id,
        )

    assert grant().status_code in (403, 409)
    WorkspaceMember.objects.create(workspace_id=scope.workspace_id, member=accounts[1].user, role=15)
    assert grant().status_code == 201
    assert ProjectMember.objects.get(project_id=scope.project_id, member=accounts[1].user).role == 15


def test_archive(accounts, service, project_scope):
    scope = project_scope
    WorkspaceMember.objects.create(workspace_id=scope.workspace_id, member=accounts[1].user, role=15)
    invitation = issue(service, accounts, scope)
    view = ProjectArchiveUnarchiveEndpoint()
    for action in [view.post, view.delete]:
        assert action(request_for(accounts[0]), slug=scope.slug, project_id=scope.project_id).status_code < 300
    invitation.refresh_from_db()
    assert invitation.closed_at is not None


def race(*actions):
    barrier = Barrier(len(actions))

    def run(action):
        try:
            barrier.wait(timeout=10)
            return action()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=len(actions)) as executor:
        return list(executor.map(run, actions))


@pytest.mark.parametrize("operation", ["settings", "accept", "lead"])
def test_removal_wins(operation, accounts, service, project_scope):
    from plane.company_sso.errors import SSOError
    from plane.app.views.project.base import ProjectViewSet

    scope = project_scope
    member = WorkspaceMember.objects.create(workspace_id=scope.workspace_id, member=accounts[1].user, role=15)
    invitation = issue(service, accounts, scope, role=15)

    def remove():
        return WorkSpaceMemberViewSet().destroy(request_for(accounts[0]), slug=scope.slug, pk=member.pk).status_code

    def change():
        if operation == "settings":
            return (
                WorkspaceMemberUserViewsEndpoint()
                .post(request_for(accounts[1], view_props={"key": 1}), slug=scope.slug)
                .status_code
            )
        if operation == "lead":
            view = ProjectViewSet()
            view.kwargs = {"slug": scope.slug, "pk": scope.project_id}
            view.request = request_for(accounts[0], project_lead=str(accounts[1].user_id))
            view.request.query_params = {}
            return view.partial_update(view.request, **view.kwargs).status_code
        try:
            service.accept(accounts[1], invitation.pk, invitation.revision)
            return 204
        except SSOError as error:
            assert error.code == "INVITE_UNAVAILABLE"
            return error.status

    result = race(remove, change)
    assert result[0] == 204 and result[1] in (200, 204, 403, 409)
    member.refresh_from_db()
    assert not member.is_active
    assert not ProjectMember.objects.filter(project_id=scope.project_id, member=member.member, is_active=True).exists()
    assert Project.objects.get(pk=scope.project_id).project_lead_id is None
    invitation.refresh_from_db()
    assert invitation.closed_at is not None


def test_self_leave(accounts, project_scope):
    scope = project_scope
    member = WorkspaceMember.objects.create(workspace_id=scope.workspace_id, member=accounts[1].user, role=15)
    project_member = ProjectMember.objects.create(project_id=scope.project_id, member=accounts[1].user, role=15)
    request = request_for(accounts[1])
    request.resolver_match = SimpleNamespace(kwargs={"slug": scope.slug})
    assert WorkSpaceMemberViewSet().leave(request, slug=scope.slug).status_code == 204
    member.refresh_from_db()
    project_member.refresh_from_db()
    assert not member.is_active and not project_member.is_active


def test_delete_project(accounts, service, project_scope):
    from plane.app.views.project.base import ProjectViewSet

    scope = project_scope
    WorkspaceMember.objects.create(workspace_id=scope.workspace_id, member=accounts[1].user, role=15)
    invitation = issue(service, accounts, scope)
    assert ProjectViewSet().destroy(request_for(accounts[0]), slug=scope.slug, pk=scope.project_id).status_code == 204
    Project.all_objects.filter(pk=scope.project_id).update(deleted_at=None)
    invitation.refresh_from_db()
    assert invitation.closed_at is not None


def test_off_preserves_reactivate(settings, scope, accounts):
    from plane.company_sso.config import SSOConfig

    settings.SSO_CONFIG = SSOConfig(mode="off")
    member = WorkspaceMember.objects.create(
        workspace_id=scope.workspace_id, member=accounts[1].user, role=15, is_active=False
    )
    call_command("reactivate_workspace_member", scope.slug, accounts[1].user.email)
    member.refresh_from_db()
    assert member.is_active


def test_create_denies_outside_lead(accounts, scope):
    from plane.app.views.project.base import ProjectViewSet

    request = request_for(accounts[0], name="Blocked", identifier="BL", project_lead=str(accounts[1].user_id))
    assert ProjectViewSet().create(request, slug=scope.slug).status_code == 403
    assert not Project.objects.filter(workspace_id=scope.workspace_id, name="Blocked").exists()


def test_project_admin_demotion(manager, accounts, project_scope, service):
    scope = project_scope
    WorkspaceMember.objects.create(workspace_id=scope.workspace_id, member=accounts[1].user, role=15)
    WorkspaceMember.objects.filter(workspace_id=scope.workspace_id, member=accounts[0].user).update(role=15)
    ProjectMember.objects.create(project_id=scope.project_id, member=manager.user, role=20)
    pk = ProjectMember.objects.get(project_id=scope.project_id, member=accounts[0].user).pk
    invitation = issue(service, accounts, scope)
    for role in (15, 20):
        assert (
            ProjectMemberViewSet()
            .partial_update(request_for(manager, role=role), slug=scope.slug, project_id=scope.project_id, pk=pk)
            .status_code
            == 200
        )
    invitation.refresh_from_db()
    assert invitation.closed_at is not None


@pytest.mark.parametrize("action", ["update", "partial_update"])
def test_workspace_write_rechecks_admin_after_permission_check(action, scope, accounts):
    from plane.app.views.workspace.base import WorkSpaceViewSet

    request = request_for(accounts[0], name="Disallowed", slug=scope.slug)
    request.method = "PUT" if action == "update" else "PATCH"
    view = WorkSpaceViewSet()
    view.kwargs = {"slug": scope.slug}
    view.request = request
    view.check_permissions(request)
    WorkspaceMember.objects.filter(workspace_id=scope.workspace_id, member=accounts[0].user).update(role=15)
    assert getattr(view, action)(request, slug=scope.slug).status_code == 403


@pytest.mark.parametrize("mode", ["off", "required"])
@pytest.mark.parametrize("endpoint", ["workspace", "project", "preferences"])
def test_settings_audit(settings, accounts, project_scope, mode, endpoint):
    from crum import impersonate
    from plane.app.views.project.base import ProjectUserViewsEndpoint
    from plane.app.views.project.member import ProjectMemberPreferenceEndpoint
    from plane.company_sso.config import SSOConfig

    if mode == "off":
        settings.SSO_CONFIG = SSOConfig(mode=mode)
    scope = project_scope
    actor = accounts[0]
    if endpoint == "workspace":
        member = WorkspaceMember.objects.get(workspace_id=scope.workspace_id, member=actor.user)
    else:
        member = ProjectMember.objects.get(project_id=scope.project_id, member=actor.user)
    before = member.updated_at
    with impersonate(actor.user):
        request = request_for(actor, view_props={"key": 1})
        if endpoint == "workspace":
            response = WorkspaceMemberUserViewsEndpoint().post(request, slug=scope.slug)
        elif endpoint == "project":
            response = ProjectUserViewsEndpoint().post(request, slug=scope.slug, project_id=scope.project_id)
        else:
            response = ProjectMemberPreferenceEndpoint().patch(
                request, slug=scope.slug, project_id=scope.project_id, member_id=actor.user_id
            )
    assert response.status_code in (200, 204)
    member.refresh_from_db()
    assert member.updated_by_id == actor.user_id
    assert member.updated_at > before


def test_reconciled_actor_cannot_finish_pending_writes(accounts, service, project_scope):
    from plane.company_sso.errors import SSOError
    from plane.company_sso.revocation import ReconciliationConfirmation, SessionRevoker

    admin, recipient = accounts
    scope = project_scope
    request = request_for(admin, members=[{"member_id": str(recipient.user_id), "role": 15}])
    WorkspaceMember.objects.create(workspace_id=scope.workspace_id, member=recipient.user, role=15)

    def reconcile():
        try:
            options = dict(
                identity_id=admin.pk,
                action="change-email",
                email="changed@corp.example",
                confirmation=ReconciliationConfirmation(admin.tenant_id, admin.object_id, uuid4(), uuid4()),
            )
            token = SessionRevoker.preview(**options)["expected"]
            SessionRevoker.reconcile(**options, expected=token)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as executor:
        executor.submit(reconcile).result(timeout=10)
    assert Identity.objects.get(pk=admin.pk).session_version > admin.session_version
    with pytest.raises(SSOError, match="ACCESS_DENIED"):
        issue(service, accounts, scope)
    kwargs = {"slug": scope.slug, "project_id": scope.project_id}
    assert ProjectMemberViewSet().create(request, **kwargs).status_code == 403
    assert ProjectArchiveUnarchiveEndpoint().post(request, **kwargs).status_code == 403
    assert not ProjectMember.objects.filter(project_id=scope.project_id, member=recipient.user).exists()
    assert Project.objects.get(pk=scope.project_id).archived_at is None
