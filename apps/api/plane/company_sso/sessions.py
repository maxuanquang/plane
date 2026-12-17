# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.db import DEFAULT_DB_ALIAS
from django.utils import timezone

from plane.authentication.utils.login import ADMIN_SESSION_KEY

from .errors import SSOError
from .models import Identity
from .revocation import SessionRevoker

EXPIRES_AT = "sso_deadline"
IDENTITY_ID = "sso_identity_id"
VERSION = "sso_version"


def bind_session(session, identity, principal):
    session[IDENTITY_ID] = str(identity.pk)
    session[VERSION] = identity.session_version
    session[EXPIRES_AT] = min(principal.expires_at.timestamp(), timezone.now().timestamp() + 86400)


def linked_identity(principal) -> Identity:
    identity = (
        Identity.objects.using(DEFAULT_DB_ALIAS)
        .select_related("user")
        .filter(
            tenant_id=principal.tenant_id,
            object_id=principal.object_id,
            disabled_at=None,
            user__is_active=True,
            user__is_bot=False,
            user__masked_at=None,
        )
        .first()
    )
    if not identity:
        raise SSOError("ACCESS_DENIED", 403)
    if (identity.user.email or "").strip().lower() != principal.email:
        SessionRevoker.disable_for_email_change(identity.pk, principal)
        raise SSOError("LINK_REQUIRED", 409)
    return identity


def require_session(request, principal, *, admin=False, allow_expired=False) -> Identity:
    session = request.session
    if not request.user.is_authenticated or bool(session.get(ADMIN_SESSION_KEY)) != admin:
        raise SSOError("NO_SESSION", 401)
    if not session.get(IDENTITY_ID):
        session.flush()
        raise SSOError("NO_SESSION", 401)
    if (
        not Identity.objects.using(DEFAULT_DB_ALIAS)
        .filter(user_id=request.user.pk, tenant_id=principal.tenant_id, object_id=principal.object_id)
        .exists()
    ):
        session.flush()
        raise SSOError("IDENTITY_CHANGED", 401)
    identity = linked_identity(principal)
    expiry = session.get(EXPIRES_AT)
    if (
        identity.user_id != request.user.pk
        or str(identity.pk) != session.get(IDENTITY_ID)
        or identity.session_version != session.get(VERSION)
        or not isinstance(expiry, (int, float))
    ):
        session.flush()
        raise SSOError("NO_SESSION", 401)
    if not allow_expired and expiry <= timezone.now().timestamp():
        raise SSOError("SESSION_EXPIRED", 401)
    return identity
