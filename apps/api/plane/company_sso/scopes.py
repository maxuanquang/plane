# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from dataclasses import dataclass
from uuid import UUID

from django.db import DEFAULT_DB_ALIAS

from plane.db.models import Project, ProjectMember, Workspace, WorkspaceMember

from .errors import SSOError


def workspace_members(workspace_id):
    return WorkspaceMember.objects.using(DEFAULT_DB_ALIAS).filter(workspace_id=workspace_id)


def project_members(workspace_id, project_id):
    return ProjectMember.objects.using(DEFAULT_DB_ALIAS).filter(workspace_id=workspace_id, project_id=project_id)


@dataclass(frozen=True)
class Scope:
    workspace_id: UUID
    slug: str
    project_id: UUID | None = None

    @classmethod
    def resolve(cls, slug: str, project_id: UUID | None = None) -> "Scope":
        workspace_id = Workspace.objects.using(DEFAULT_DB_ALIAS).filter(slug=slug).values_list("pk", flat=True).first()
        if workspace_id is None:
            raise SSOError("NOT_FOUND", 404)
        scope = cls(workspace_id, slug, project_id)
        scope.check()
        return scope

    def check(self) -> None:
        if not Workspace.objects.using(DEFAULT_DB_ALIAS).filter(pk=self.workspace_id, slug=self.slug).exists():
            raise SSOError("NOT_FOUND", 404)
        if (
            self.project_id is not None
            and not Project.objects.using(DEFAULT_DB_ALIAS)
            .filter(pk=self.project_id, workspace_id=self.workspace_id, archived_at__isnull=True)
            .exists()
        ):
            raise SSOError("NOT_FOUND", 404)

    def require_admin(self, user_id: UUID) -> None:
        workspace = workspace_members(self.workspace_id).filter(member_id=user_id, is_active=True)
        if self.project_id is None:
            authorized = workspace.filter(role=20).exists()
        else:
            authorized = (
                workspace.exists()
                and project_members(self.workspace_id, self.project_id)
                .filter(member_id=user_id, role=20, is_active=True)
                .exists()
            )
        if not authorized:
            raise SSOError("ACCESS_DENIED", 403)

    def invitation_keys(self) -> dict:
        return {"project_id": self.project_id} if self.project_id else {"workspace_id": self.workspace_id}


def project_role_allowed(workspace_role: int, project_role: int) -> bool:
    return workspace_role == 15 or workspace_role == project_role
