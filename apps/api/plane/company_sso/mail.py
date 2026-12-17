# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from uuid import UUID

from django.conf import settings
from django.db.models import Exists, OuterRef

from .scopes import Scope, project_members, workspace_members


def legacy_mail_enabled() -> bool:
    return settings.SSO_CONFIG.mode == "off"


def valid_delivery_version(version: int | None) -> bool:
    return type(version) is int and 0 < version < 2**63


def can_deliver(identity_id: UUID, version: int, scope: Scope) -> bool:
    """Check exact-scope membership for mail carrying object information."""
    from .invitations import InvitationService

    if legacy_mail_enabled() or not valid_delivery_version(version):
        return False
    recipients = (
        InvitationService(settings.SSO_CONFIG)
        ._eligible()
        .filter(pk=identity_id, session_version=version)
        .exclude(normalized_email__endswith=".invalid")
    )
    recipients = recipients.filter(
        Exists(
            workspace_members(scope.workspace_id).filter(
                member_id=OuterRef("user_id"),
                is_active=True,
                workspace__slug=scope.slug,
                workspace__deleted_at__isnull=True,
            )
        )
    )
    if scope.project_id is not None:
        recipients = recipients.filter(
            Exists(
                project_members(scope.workspace_id, scope.project_id).filter(
                    member_id=OuterRef("user_id"),
                    is_active=True,
                    project__workspace_id=scope.workspace_id,
                    project__deleted_at__isnull=True,
                    project__archived_at__isnull=True,
                )
            )
        )
    return recipients.exists()
