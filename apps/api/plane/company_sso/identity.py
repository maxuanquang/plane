# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
from os import geteuid
from uuid import UUID, uuid4

from django.db import DEFAULT_DB_ALIAS, IntegrityError, transaction
from django.db.models import Q
from django.db.models.functions import Lower, Trim
from django.utils.crypto import constant_time_compare, salted_hmac

from plane.db.models import Profile, User
from plane.db.models.user import get_default_onboarding

from .access import VerifiedPrincipal
from .audit import audit_event
from .errors import SSOError
from .locks import LockKeys, lock_rows
from .models import Identity
from .revocation import ReconciliationConfirmation, SessionRevoker


def _eligible(user: User) -> bool:
    return user.is_active and not user.is_bot and user.masked_at is None


def _unique_violation(error: IntegrityError) -> bool:
    return getattr(error.__cause__, "sqlstate", getattr(error.__cause__, "pgcode", None)) == "23505"


def _email_exists(email: str) -> bool:
    return (
        User.objects.using(DEFAULT_DB_ALIAS)
        .alias(normalized_email=Lower(Trim("email")))
        .filter(normalized_email=email)
        .exists()
    )


class _VerifiedEmailChanged(Exception):
    def __init__(self, identity_id: UUID):
        self.identity_id = identity_id


def _resolve(principal: VerifiedPrincipal, *, create: bool) -> Identity | None:
    with transaction.atomic(using=DEFAULT_DB_ALIAS):
        identities = Identity.objects.using(DEFAULT_DB_ALIAS)
        match = identities.filter(tenant_id=principal.tenant_id, object_id=principal.object_id).first()
        if match is not None:
            rows = lock_rows(LockKeys(identity_ids={match.pk}, user_ids={match.user_id}))
            identity = rows.identities.get(match.pk)
            user = rows.users.get(match.user_id)
            if (
                identity is None
                or user is None
                or identity.user_id != user.pk
                or (identity.tenant_id, identity.object_id) != (principal.tenant_id, principal.object_id)
                or identity.disabled_at is not None
                or not _eligible(user)
            ):
                raise SSOError("ACCESS_DENIED", 403)
            if (user.email or "").strip().lower() != principal.email:
                raise _VerifiedEmailChanged(identity.pk)
            return identity

        if _email_exists(principal.email):
            # A concurrent first login can commit between the pair and email reads.
            if create and identities.filter(tenant_id=principal.tenant_id, object_id=principal.object_id).exists():
                return None
            raise SSOError("LINK_REQUIRED", 409)
        if not create:
            return None

        user = User(
            username=uuid4().hex,
            email=principal.email,
            is_email_verified=True,
            is_email_valid=True,
            display_name=(principal.display_name or User.get_display_name(principal.email))[:255],
        )
        user.set_unusable_password()
        user.save(using=DEFAULT_DB_ALIAS)
        Profile.objects.using(DEFAULT_DB_ALIAS).create(
            user=user,
            is_onboarded=True,
            onboarding_step={**get_default_onboarding(), "profile_complete": True},
        )
        identity = identities.create(tenant_id=principal.tenant_id, object_id=principal.object_id, user=user)
        audit_event(
            action="create",
            reason="first_login",
            result="success",
            request_id=uuid4(),
            identity_id=identity.pk,
            user_id=user.pk,
        )
        return identity


class IdentityService:
    @staticmethod
    def resolve(principal: VerifiedPrincipal) -> Identity:
        try:
            try:
                identity = _resolve(principal, create=True)
            except IntegrityError as error:
                if not _unique_violation(error):
                    raise
                identity = _resolve(principal, create=False)
                if identity is None:
                    raise
            else:
                if identity is None:
                    identity = _resolve(principal, create=False)
                    if identity is None:
                        raise SSOError("ACCESS_DENIED", 403)
        except _VerifiedEmailChanged as error:
            SessionRevoker.disable_for_email_change(error.identity_id, principal)
            raise SSOError("LINK_REQUIRED", 409) from None

        if principal.display_name:
            first_name, _, last_name = principal.display_name.partition(" ")
            User.objects.using(DEFAULT_DB_ALIAS).alias(normalized_email=Lower(Trim("email"))).filter(
                pk=identity.user_id,
                normalized_email=principal.email,
                is_active=True,
                is_bot=False,
                masked_at__isnull=True,
            ).update(first_name=first_name[:255], last_name=last_name[:255])
        return identity

    @staticmethod
    def link(
        user_id: UUID,
        tenant_id: UUID,
        object_id: UUID,
        *,
        expected: str | None,
        confirmation: ReconciliationConfirmation | None = None,
    ) -> str | dict:
        operator_uid = geteuid()
        if confirmation and (tenant_id, object_id) != (confirmation.tenant_id, confirmation.object_id):
            return "conflict"
        try:
            with transaction.atomic(using=DEFAULT_DB_ALIAS):
                identities = Identity.objects.using(DEFAULT_DB_ALIAS)
                matching_links = identities.filter(Q(user_id=user_id) | Q(tenant_id=tenant_id, object_id=object_id))
                match_ids = set(matching_links.values_list("pk", flat=True))
                rows = lock_rows(LockKeys(identity_ids=match_ids, user_ids={user_id}))
                user = rows.users.get(user_id)
                if user is None or not user.email or not _eligible(user):
                    return "conflict"

                # A link can be inserted while this transaction waits for the user lock.
                if set(matching_links.values_list("pk", flat=True)) != rows.identities.keys():
                    return "conflict"
                links = list(rows.identities.values())
                if not links:
                    status = "new"
                elif len(links) == 1 and (
                    links[0].user_id,
                    links[0].tenant_id,
                    links[0].object_id,
                    links[0].disabled_at,
                ) == (user_id, tenant_id, object_id, None):
                    status = "unchanged"
                else:
                    return "conflict"

                snapshot = json.dumps(
                    (
                        status,
                        user_id,
                        tenant_id,
                        object_id,
                        user.email,
                        user.updated_at,
                        [(row.pk, row.session_version) for row in links],
                        (confirmation.operator_id, confirmation.request_id, operator_uid) if confirmation else None,
                    ),
                    default=str,
                )
                token = salted_hmac("company_sso.identity.link", snapshot, algorithm="sha256").hexdigest()
                if expected is None:
                    if confirmation is None:
                        return f"{status} {token}"
                    return {
                        "status": status,
                        "action": "link",
                        "identity_id": links[0].pk if links else None,
                        "user_id": user_id,
                        "tenant_id": tenant_id,
                        "object_id": object_id,
                        "state": "enabled" if links else "unlinked",
                        "session_version": links[0].session_version if links else None,
                        "destination": None,
                        "operator_id": confirmation.operator_id,
                        "request_id": confirmation.request_id,
                        "expected": token,
                    }
                if not constant_time_compare(expected, token):
                    return "conflict"
                identity = (
                    identities.create(user_id=user_id, tenant_id=tenant_id, object_id=object_id)
                    if status == "new"
                    else links[0]
                )
                audit_event(
                    action="link",
                    reason="administrative_reconciliation",
                    result=status,
                    request_id=confirmation.request_id if confirmation else uuid4(),
                    identity_id=identity.pk,
                    user_id=user_id,
                    operator_id=confirmation.operator_id if confirmation else None,
                    operator_uid=operator_uid,
                )
                return status
        except IntegrityError as error:
            if not _unique_violation(error):
                raise
            return "conflict"
