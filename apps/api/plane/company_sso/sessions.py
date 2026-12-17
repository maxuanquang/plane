# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from uuid import uuid4

from django.contrib.auth import login
from django.db import IntegrityError, transaction
from django.utils import timezone

from plane.authentication.utils.login import ADMIN_SESSION_KEY
from plane.db.models import Profile, Session, User, WorkspaceMember
from plane.license.models import Instance, InstanceAdmin
from .models import Identity


def has_workspace(user_id):
    return (
        WorkspaceMember.objects.using("default")
        .filter(member_id=user_id, is_active=True, workspace__deleted_at__isnull=True)
        .exists()
    )


def eligible(identity):
    return identity and not identity.disabled_at and identity.user.is_active and not identity.user.is_bot


def is_admin(identity):
    return (
        identity.user.has_usable_password()
        and InstanceAdmin.objects.using("default")
        .filter(instance=Instance.objects.using("default").first(), user_id=identity.user_id, role=20)
        .exists()
    )


@transaction.atomic
def set_disabled(identity_id, disabled):
    identity = Identity.objects.select_for_update().get(pk=identity_id)
    if disabled != bool(identity.disabled_at):
        identity.disabled_at = timezone.now() if disabled else None
        identity.session_version += 1
        identity.save(update_fields=["disabled_at", "session_version"])
    Session.objects.filter(user_id=str(identity.user_id)).delete()
    return identity


def matching_identity(claims, *, lock=False):
    identities = Identity.objects.using("default").select_related("user")
    if lock:
        identities = identities.select_for_update()
    identity = identities.filter(tenant_id=claims.tenant_id, object_id=claims.object_id).first()
    if identity and identity.user.email != claims.email and not identity.disabled_at:
        return set_disabled(identity.pk, True)
    return identity


def stamp(request, identity, source):
    request.session["gateway_identity"] = str(identity.pk)
    request.session["gateway_version"] = identity.session_version
    request.session["gateway_source"] = source


def valid_session(request, admin, internal):
    if not request.user.is_authenticated:
        return False
    if internal:
        identity = Identity.objects.using("default").select_related("user").filter(user_id=request.user.pk).first()
    else:
        identity = matching_identity(request.gateway_claims)
    return (
        eligible(identity)
        and identity.user_id == request.user.pk
        and request.session.get("gateway_identity") == str(identity.pk)
        and request.session.get("gateway_version") == identity.session_version
        and request.session.get("gateway_source") == ("admin" if admin else "web")
        and bool(request.session.get(ADMIN_SESSION_KEY)) == admin
        and (not admin or is_admin(identity))
    )


@transaction.atomic
def open_session(request):
    claims = request.gateway_claims
    identity = matching_identity(claims, lock=True)
    if not identity and User.objects.using("default").filter(email__iexact=claims.email).exists():
        # Another first login can commit between the two lookups. Never link by email.
        identity = matching_identity(claims, lock=True)
        if not identity:
            return False
    if not identity:
        try:
            with transaction.atomic():
                user = User(email=claims.email, username=uuid4().hex, is_password_autoset=True)
                user.set_unusable_password()
                user.save(force_insert=True)
                Profile.objects.create(user=user, is_onboarded=True)
                identity = Identity.objects.create(tenant_id=claims.tenant_id, object_id=claims.object_id, user=user)
        except IntegrityError:
            # The first concurrent login may have committed while this transaction waited.
            identity = matching_identity(claims, lock=True)
    if not eligible(identity) or identity.user.email != claims.email:
        # A changed UPN must commit the revocation before the view denies access.
        return False
    identity.last_login_at = timezone.now()
    identity.save(update_fields=["last_login_at"])
    login(request, identity.user)
    stamp(request, identity, "web")
    return True
