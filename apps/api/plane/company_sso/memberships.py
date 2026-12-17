# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from functools import partial
from uuid import UUID

from django.core.cache import cache
from django.db import DEFAULT_DB_ALIAS, transaction
from django.db.models import Max, Min

from plane.db.models import ProjectMember, ProjectUserProperty, WorkspaceMember
from plane.utils.cache import invalidate_cache_directly

from .errors import SSOError
from .models import CloseReason, Invitation
from .scopes import Scope, project_members, workspace_members


def _activate(members, existing, role: int, **keys) -> None:
    if members.model is ProjectMember and (existing is None or not existing.is_active):
        # Match Plane's project grant behavior and preserve existing settings.
        properties = ProjectUserProperty.objects.using(DEFAULT_DB_ALIAS).filter(
            workspace_id=keys["workspace_id"], user_id=keys["member_id"]
        )
        sort_order = properties.aggregate(first=Min("sort_order"))["first"]
        properties.get_or_create(
            project_id=keys["project_id"],
            defaults={
                "workspace_id": keys["workspace_id"],
                "user_id": keys["member_id"],
                "sort_order": sort_order - 10000 if sort_order is not None else 65535,
            },
        )
    if existing is None:
        if members.model is ProjectMember:
            members.bulk_create([ProjectMember(role=role, **keys)])
        else:
            members.create(role=role, **keys)
    elif not existing.is_active or existing.role != role:
        existing.is_active = True
        existing.role = role
        existing.save(using=DEFAULT_DB_ALIAS, update_fields=["role", "is_active", "updated_at"])


def accept_membership(scope: Scope, user_id: UUID, invitation: Invitation) -> CloseReason:
    """Write the membership, using primary reads under the caller's scope lock."""
    workspace = scope.project_id is None
    keys = {"workspace_id": scope.workspace_id, "member_id": user_id}
    if workspace:
        members = workspace_members(scope.workspace_id)
        model = WorkspaceMember
    else:
        keys["project_id"] = scope.project_id
        members = project_members(scope.workspace_id, scope.project_id)
        model = ProjectMember

    existing = members.filter(member_id=user_id).first()
    if existing is not None and existing.is_active:
        return CloseReason.ALREADY_MEMBER

    latest_deletion = model.all_objects.using(DEFAULT_DB_ALIAS).filter(**keys).aggregate(last=Max("deleted_at"))["last"]
    removal_times = (latest_deletion, existing.updated_at if existing is not None else None)
    if any(removed_at is not None and invitation.created_at <= removed_at for removed_at in removal_times):
        raise SSOError("INVITE_UNAVAILABLE", 409)
    if (
        workspace
        and ProjectMember.objects.using(DEFAULT_DB_ALIAS)
        .filter(workspace_id=scope.workspace_id, member_id=user_id, is_active=True)
        .exists()
    ):
        raise SSOError("INVITE_UNAVAILABLE", 409)

    _activate(members, existing, invitation.role, **keys)
    return CloseReason.ACCEPTED


def grant_project_membership(scope: Scope, user_id: UUID, role: int, existing: ProjectMember | None) -> None:
    _activate(
        project_members(scope.workspace_id, scope.project_id),
        existing,
        role,
        workspace_id=scope.workspace_id,
        project_id=scope.project_id,
        member_id=user_id,
    )


def _invalidate_membership_cache(scope: Scope) -> None:
    workspace = f"/api/workspaces/{scope.slug}"
    invitations = f"/api/company-sso/v1/workspaces/{scope.slug}"
    paths = [
        "/api/users/me/workspaces/",
        "/api/users/me/settings/",
        f"{workspace}/members/",
        f"{workspace}/workspace-members/me/",
        f"{workspace}/projects/",
        f"{workspace}/invitations/",
        "/api/company-sso/v1/invitations/",
        f"{invitations}/",
    ]
    if scope.project_id is not None:
        project = f"{workspace}/projects/{scope.project_id}"
        paths += [f"{project}/members/", f"{project}/project-members/me/", f"{project}/invitations/"]
    cache.delete("/api/workspaces/")
    for path in paths:
        invalidate_cache_directly(path=path, user=False, multiple=hasattr(cache, "delete_pattern"))


def invalidate_membership_on_commit(scope: Scope) -> None:
    transaction.on_commit(partial(_invalidate_membership_cache, scope), using=DEFAULT_DB_ALIAS, robust=True)
