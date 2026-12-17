# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
from dataclasses import dataclass
from os import geteuid
from uuid import UUID, uuid4

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import DEFAULT_DB_ALIAS, IntegrityError, transaction
from django.db.models import Q
from django.db.models.functions import Lower, Trim
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from plane.db.models import User
from plane.db.models.session import Session

from .access import VerifiedPrincipal
from .audit import audit_event
from .locks import LockKeys, lock_rows
from .models import Identity, Invitation


@dataclass(frozen=True)
class ReconciliationConfirmation:
    tenant_id: UUID
    object_id: UUID
    operator_id: UUID
    request_id: UUID


class ReconciliationConflict(ValueError):
    pass


def _lock_account(identity_id: UUID) -> tuple[Identity, User]:
    match = Identity.objects.using(DEFAULT_DB_ALIAS).filter(pk=identity_id).first()
    if match is None:
        raise ReconciliationConflict("conflict")
    rows = lock_rows(LockKeys(identity_ids={identity_id}, user_ids={match.user_id}))
    identity = rows.identities.get(identity_id)
    user = rows.users.get(match.user_id)
    if identity is None or user is None or identity.user_id != user.pk:
        raise ReconciliationConflict("conflict")
    return identity, user


def _set_disabled(identity: Identity, disabled_at) -> None:
    identity.session_version += 1
    identity.disabled_at = disabled_at
    identity.save(using=DEFAULT_DB_ALIAS, update_fields=["session_version", "disabled_at"])


def _disable(identity: Identity) -> int:
    now = timezone.now()
    _set_disabled(identity, now)
    pending = Invitation.objects.using(DEFAULT_DB_ALIAS).filter(
        Q(inviter_id=identity.pk) | Q(invitee_id=identity.pk), closed_at__isnull=True
    )
    scopes = list(pending.values_list("pk", "workspace_id"))
    lock_rows(
        LockKeys(
            workspace_invitation_ids={pk for pk, workspace_id in scopes if workspace_id is not None},
            project_invitation_ids={pk for pk, workspace_id in scopes if workspace_id is None},
        )
    )
    pending.update(closed_at=now, close_reason=Invitation.CloseReason.REVOKED)
    count, _ = Session.objects.using(DEFAULT_DB_ALIAS).filter(user_id=str(identity.user_id)).delete()
    return count


def _destination(identity: Identity, user: User, action: str, email: str | None) -> str | None:
    if action == "change-email" and email:
        destination = email.strip().lower()
        validate_email(destination)
        if len(destination) > 255 or destination.endswith(".invalid"):
            raise ReconciliationConflict("conflict")
    elif action == "retire-email" and email is None and identity.disabled_at and user.email:
        if user.email.endswith(".invalid"):
            raise ReconciliationConflict("conflict")
        destination = f"{identity.pk}@retired.invalid"
    elif action == "disable" and email is None and identity.disabled_at is None:
        return None
    elif action == "enable" and email is None and identity.disabled_at and user.email:
        if user.is_active and not user.is_bot and user.masked_at is None and not user.email.endswith(".invalid"):
            return None
        raise ReconciliationConflict("conflict")
    else:
        raise ReconciliationConflict("conflict")

    if (
        User.objects.using(DEFAULT_DB_ALIAS)
        .alias(normalized_email=Lower(Trim("email")))
        .filter(normalized_email=destination)
        .exists()
    ):
        raise ReconciliationConflict("conflict")
    return destination


def _reconcile(
    identity_id: UUID,
    action: str,
    expected: str | None,
    email: str | None,
    confirmation: ReconciliationConfirmation,
) -> dict:
    operator_uid = geteuid()
    with transaction.atomic(using=DEFAULT_DB_ALIAS):
        identity, user = _lock_account(identity_id)
        if (identity.tenant_id, identity.object_id) != (confirmation.tenant_id, confirmation.object_id):
            raise ReconciliationConflict("conflict")
        destination = _destination(identity, user, action, email)
        snapshot = json.dumps(
            (
                action,
                confirmation.operator_id,
                confirmation.request_id,
                operator_uid,
                destination,
                identity.pk,
                identity.tenant_id,
                identity.object_id,
                identity.session_version,
                identity.disabled_at,
                user.pk,
                user.email,
                user.updated_at,
                user.is_active,
                user.is_bot,
                user.masked_at,
            ),
            default=str,
        )
        token = salted_hmac("company_sso.identity.reconcile", snapshot, algorithm="sha256").hexdigest()
        if expected is None:
            return {
                "status": "ready",
                "action": action,
                "identity_id": identity.pk,
                "user_id": user.pk,
                "tenant_id": identity.tenant_id,
                "object_id": identity.object_id,
                "state": "disabled" if identity.disabled_at else "enabled",
                "session_version": identity.session_version,
                "destination": f"***@{destination.rsplit('@', 1)[-1]}" if destination else None,
                "operator_id": confirmation.operator_id,
                "request_id": confirmation.request_id,
                "expected": token,
            }
        if not constant_time_compare(expected, token):
            raise ReconciliationConflict("conflict")

        if action != "enable":
            _disable(identity)
        if destination is not None:
            User.objects.using(DEFAULT_DB_ALIAS).filter(pk=user.pk).update(email=destination, updated_at=timezone.now())
        if action in {"enable", "change-email"}:
            _set_disabled(identity, None)
        audit_event(
            action=action,
            reason="administrative_reconciliation",
            result="applied",
            request_id=confirmation.request_id,
            identity_id=identity.pk,
            user_id=user.pk,
            operator_id=confirmation.operator_id,
            operator_uid=operator_uid,
        )
        return {"status": "applied", "request_id": confirmation.request_id}


def _operator_uuid(actor: str) -> UUID | None:
    try:
        return UUID(actor)
    except ValueError:
        return None


class SessionRevoker:
    @staticmethod
    def disable(identity_id: UUID, reason: str, actor: str) -> int:
        with transaction.atomic(using=DEFAULT_DB_ALIAS):
            identity, _ = _lock_account(identity_id)
            count = _disable(identity)
            audit_event(
                action="disable",
                reason=reason
                if reason in {"operator_disabled", "offboarding", "security_review"}
                else "internal_revocation",
                result="applied",
                request_id=uuid4(),
                identity_id=identity.pk,
                user_id=identity.user_id,
                operator_id=_operator_uuid(actor),
                operator_uid=geteuid(),
            )
            return count

    @staticmethod
    def disable_for_email_change(identity_id: UUID, principal: VerifiedPrincipal) -> None:
        with transaction.atomic(using=DEFAULT_DB_ALIAS, durable=True):
            identity, user = _lock_account(identity_id)
            if (
                identity.disabled_at is None
                and (identity.tenant_id, identity.object_id) == (principal.tenant_id, principal.object_id)
                and (user.email or "").strip().lower() != principal.email
            ):
                _disable(identity)
                audit_event(
                    action="disable",
                    reason="email_changed",
                    result="applied",
                    request_id=uuid4(),
                    identity_id=identity.pk,
                    user_id=identity.user_id,
                )

    @staticmethod
    def preview(identity_id: UUID, action: str, email: str | None, *, confirmation: ReconciliationConfirmation) -> dict:
        try:
            return _reconcile(identity_id, action, None, email, confirmation)
        except ValidationError as error:
            raise ReconciliationConflict("conflict") from error

    @staticmethod
    def reconcile(
        identity_id: UUID, action: str, expected: str, email: str | None, *, confirmation: ReconciliationConfirmation
    ) -> None:
        try:
            _reconcile(identity_id, action, expected, email, confirmation)
        except ValidationError as error:
            raise ReconciliationConflict("conflict") from error
        except IntegrityError as error:
            if getattr(error.__cause__, "sqlstate", getattr(error.__cause__, "pgcode", None)) != "23505":
                raise
            raise ReconciliationConflict("conflict") from error
