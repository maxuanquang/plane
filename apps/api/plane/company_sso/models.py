# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class Identity(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant_id = models.UUIDField(editable=False)
    object_id = models.UUIDField(editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, editable=False)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    last_login_at = models.DateTimeField(blank=True, null=True)
    disabled_at = models.DateTimeField(blank=True, null=True)
    session_version = models.PositiveBigIntegerField(default=1)

    class Meta:
        db_table = "company_sso_identities"
        constraints = [
            models.UniqueConstraint(fields=("tenant_id", "object_id"), name="sso_identity_pair_unique"),
            models.CheckConstraint(condition=models.Q(session_version__gt=0), name="sso_session_version_positive"),
        ]
