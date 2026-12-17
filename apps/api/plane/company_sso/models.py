# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from uuid import uuid4

from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class Identity(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    tenant_id = models.UUIDField(editable=False)
    object_id = models.UUIDField(editable=False)
    user = models.OneToOneField("db.User", on_delete=models.PROTECT, editable=False)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    last_login_at = models.DateTimeField(null=True, blank=True)
    disabled_at = models.DateTimeField(null=True, blank=True)
    session_version = models.PositiveBigIntegerField(default=1)

    class Meta:
        db_table = "company_sso_identities"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "object_id"], name="sso_identity_pair_unique"),
            models.CheckConstraint(condition=Q(session_version__gt=0), name="sso_session_version_positive"),
        ]


class CloseReason(models.TextChoices):
    ACCEPTED = "accepted"
    REVOKED = "revoked"
    EXPIRED = "expired"
    ALREADY_MEMBER = "already_member"


class Invitation(models.Model):
    CloseReason = CloseReason

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    inviter = models.ForeignKey(Identity, on_delete=models.PROTECT, related_name="sent_invitations")
    invitee = models.ForeignKey(Identity, on_delete=models.PROTECT, related_name="received_invitations")
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, null=True, blank=True)
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, null=True, blank=True)
    role = models.PositiveSmallIntegerField()
    revision = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    expires_at = models.DateTimeField()
    closed_at = models.DateTimeField(null=True, blank=True)
    close_reason = models.CharField(max_length=14, choices=CloseReason.choices, null=True, blank=True)

    class Meta:
        db_table = "company_sso_invitations"
        constraints = [
            models.CheckConstraint(
                condition=Q(workspace__isnull=False, project__isnull=True)
                | Q(workspace__isnull=True, project__isnull=False),
                name="sso_invitation_one_scope",
            ),
            models.CheckConstraint(condition=Q(role__in=(5, 15, 20)), name="sso_invitation_valid_role"),
            models.CheckConstraint(condition=Q(revision__gt=0), name="sso_invitation_revision_positive"),
            models.CheckConstraint(condition=Q(expires_at__gt=F("created_at")), name="sso_invitation_valid_expiry"),
            models.CheckConstraint(
                condition=Q(closed_at__isnull=True, close_reason__isnull=True)
                | Q(closed_at__isnull=False, close_reason__isnull=False, close_reason__in=CloseReason.values),
                name="sso_invitation_valid_closure",
            ),
            models.UniqueConstraint(
                fields=["workspace", "invitee"],
                condition=Q(closed_at__isnull=True, workspace__isnull=False),
                name="sso_invitation_workspace_open",
            ),
            models.UniqueConstraint(
                fields=["project", "invitee"],
                condition=Q(closed_at__isnull=True, project__isnull=False),
                name="sso_invitation_project_open",
            ),
        ]
        indexes = [
            models.Index(
                fields=["invitee", "expires_at"],
                condition=Q(closed_at__isnull=True),
                name="sso_invitation_recipient_open",
            ),
        ]
