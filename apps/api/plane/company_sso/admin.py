# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.db import DEFAULT_DB_ALIAS

from plane.license.models import Instance, InstanceAdmin

from .errors import SSOError


def require_admin(identity):
    instance = Instance.objects.using(DEFAULT_DB_ALIAS).first()
    if (
        not instance
        or not InstanceAdmin.objects.using(DEFAULT_DB_ALIAS)
        .filter(user_id=identity.user_id, instance=instance, role=20)
        .exists()
    ):
        raise SSOError("ACCESS_DENIED", 403)
