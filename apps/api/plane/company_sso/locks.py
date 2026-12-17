# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from collections.abc import Set
from dataclasses import dataclass
from typing import TypeVar
from uuid import UUID

from django.db import DEFAULT_DB_ALIAS, connections
from django.db.models import Model
from django.db.transaction import TransactionManagementError

from plane.db.models import Project, ProjectMember, User, Workspace, WorkspaceMember

from .models import Identity, Invitation


@dataclass(frozen=True)
class LockKeys:
    """IDs discovered before locking. Supply workspace IDs even for missing members."""

    identity_ids: Set[UUID] = frozenset()
    user_ids: Set[UUID] = frozenset()
    workspace_ids: Set[UUID] = frozenset()
    project_ids: Set[UUID] = frozenset()
    workspace_member_ids: Set[UUID] = frozenset()
    project_member_ids: Set[UUID] = frozenset()
    workspace_invitation_ids: Set[UUID] = frozenset()
    project_invitation_ids: Set[UUID] = frozenset()


@dataclass(frozen=True)
class LockedRows:
    identities: dict[UUID, Identity]
    users: dict[UUID, User]
    workspaces: dict[UUID, Workspace]
    projects: dict[UUID, Project]
    workspace_members: dict[UUID, WorkspaceMember]
    project_members: dict[UUID, ProjectMember]
    workspace_invitations: dict[UUID, Invitation]
    project_invitations: dict[UUID, Invitation]


ModelT = TypeVar("ModelT", bound=Model)


def _lock(model: type[ModelT], ids: Set[UUID], **filters) -> dict[UUID, ModelT]:
    rows = model._base_manager.using(DEFAULT_DB_ALIAS).filter(pk__in=ids, **filters).order_by("pk").select_for_update()
    return {row.pk: row for row in rows}


def lock_rows(keys: LockKeys) -> LockedRows:
    """Acquire all locks in order in the caller's primary DB transaction.

    Missing rows are omitted. Recheck scope, state and authorization against
    these freshly read rows before applying writes in the same transaction.
    """
    if not connections[DEFAULT_DB_ALIAS].in_atomic_block:
        raise TransactionManagementError("SSO row locks require transaction.atomic() on the primary database.")

    return LockedRows(
        identities=_lock(Identity, keys.identity_ids),
        users=_lock(User, keys.user_ids),
        workspaces=_lock(Workspace, keys.workspace_ids),
        projects=_lock(Project, keys.project_ids),
        workspace_members=_lock(WorkspaceMember, keys.workspace_member_ids),
        project_members=_lock(ProjectMember, keys.project_member_ids),
        workspace_invitations=_lock(Invitation, keys.workspace_invitation_ids, workspace__isnull=False),
        project_invitations=_lock(Invitation, keys.project_invitation_ids, project__isnull=False),
    )
