# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.db import DEFAULT_DB_ALIAS, transaction
from django.http import HttpRequest
from django.utils import timezone

from plane.authentication.utils.login import ADMIN_SESSION_KEY, user_login
from plane.db.models.session import Session

from .audit import audit_event
from .errors import SSOError
from .identity import IdentityService
from .locks import LockKeys, lock_rows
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


def logout_identity(request, principal) -> Identity | None:
    # A lost response may leave a browser holding a key for a deleted row.
    # Read the store before is_empty() so stale keys are resolved first.
    session = request.session
    if session.get(ADMIN_SESSION_KEY):
        raise SSOError("NO_SESSION", 401)
    if session.is_empty():
        return None
    # Never use require_session's mismatch cleanup for a delayed logout.
    if not request.user.is_authenticated:
        raise SSOError("NO_SESSION", 401)
    actor = (
        Identity.objects.using(DEFAULT_DB_ALIAS)
        .filter(user_id=request.user.pk, tenant_id=principal.tenant_id, object_id=principal.object_id)
        .first()
    )
    if not actor or str(actor.pk) != session.get(IDENTITY_ID) or actor.session_version != session.get(VERSION):
        raise SSOError("IDENTITY_CHANGED", 401)
    return actor


def require_session(request, principal, *, admin=False, allow_expired=False) -> Identity:
    session = request.session
    if not request.user.is_authenticated:
        if session.get(IDENTITY_ID):
            session.flush()
        raise SSOError("NO_SESSION", 401)
    if bool(session.get(ADMIN_SESSION_KEY)) != admin:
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


def open_session(request: HttpRequest, intent: str) -> Identity:
    if intent not in ("initial", "resume", "interactive"):
        raise SSOError("INVALID_REQUEST", 400)
    principal = request.sso_principal
    previous = None
    if request.user.is_authenticated or request.session.get(IDENTITY_ID) or intent == "resume":
        previous = require_session(request, principal, allow_expired=True)
        if request.session[EXPIRES_AT] > timezone.now().timestamp():
            return previous

    # T1 must commit independently, including revocation on a changed email.
    resolved = IdentityService.resolve(principal)
    try:
        with transaction.atomic(using=DEFAULT_DB_ALIAS):
            rows = lock_rows(LockKeys(identity_ids={resolved.pk}, user_ids={resolved.user_id}))
            actor = rows.identities.get(resolved.pk)
            user = rows.users.get(resolved.user_id)
            if (
                not actor
                or not user
                or actor.user_id != user.pk
                or actor.disabled_at
                or actor.session_version != resolved.session_version
                or (actor.tenant_id, actor.object_id) != (principal.tenant_id, principal.object_id)
                or not user.is_active
                or user.is_bot
                or user.masked_at
                or (user.email or "").strip().lower() != principal.email
            ):
                raise SSOError("ACCESS_DENIED", 403)
            if previous:
                # The cached session can outlive logout or another tab's successful resume.
                record = (
                    Session.objects.using(DEFAULT_DB_ALIAS)
                    .select_for_update()
                    .filter(pk=request.session.session_key, user_id=str(user.pk), expire_date__gt=timezone.now())
                    .first()
                )
                if (
                    not record
                    or record.get_decoded() != dict(request.session.items())
                    or previous.pk != actor.pk
                    or previous.session_version != actor.session_version
                ):
                    raise SSOError("NO_SESSION", 401)
            if principal.expires_at <= timezone.now():
                raise SSOError("INVALID_ASSERTION", 401)
            request.session.flush()
            user_login(request, user, is_app=True)
            bind_session(request.session, actor, principal)
            request.session.save()
            actor.last_login_at = timezone.now()
            actor.save(update_fields=["last_login_at"], using=DEFAULT_DB_ALIAS)
            audit_event(
                action="login",
                reason=intent,
                result="success",
                request_id=request.sso_request_id,
                identity_id=actor.pk,
                user_id=user.pk,
            )
    except Exception as error:
        # Never let response middleware persist an in-memory login after rollback.
        request.session = type(request.session)()
        if isinstance(error, SSOError):
            raise
        raise SSOError("IDENTITY_UNAVAILABLE", 503) from error
    request.sso_session_saved = True
    return actor
