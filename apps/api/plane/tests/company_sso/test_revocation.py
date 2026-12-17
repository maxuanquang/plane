# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from dataclasses import replace
from datetime import timedelta
from io import StringIO
from uuid import uuid4

import pytest
from django.core.management import CommandError, call_command
from django.utils import timezone

from plane.company_sso.access import VerifiedPrincipal
from plane.company_sso.errors import SSOError
from plane.company_sso.identity import IdentityService
from plane.company_sso.models import Invitation
from plane.company_sso.revocation import SessionRevoker
from plane.db.models.session import Session, SessionStore

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def principal():
    return VerifiedPrincipal(uuid4(), uuid4(), "employee@corp.example", None, timezone.now())


def session_store(identity):
    store = SessionStore()
    store["_auth_user_id"] = str(identity.user_id)
    store["sso_session_version"] = identity.session_version
    return store


def preview(action, identity, *options):
    output = StringIO()
    call_command("sso_identity", action, str(identity.pk), *options, stdout=output)
    status, token = output.getvalue().split()
    assert status == "ready"
    return token


def test_disable_enable_and_late_write(principal, workspace):
    identity = IdentityService.resolve(principal)
    other = IdentityService.resolve(replace(principal, object_id=uuid4(), email="other@corp.example"))
    for inviter, invitee in ((identity, other), (other, identity)):
        Invitation.objects.create(
            workspace=workspace,
            inviter=inviter,
            invitee=invitee,
            role=20,
            expires_at=timezone.now() + timedelta(days=1),
        )
    late = session_store(identity)
    session_store(identity).save()
    session_store(other).save()

    assert SessionRevoker.disable(identity.pk, "operator_disabled", "operator") == 1
    SessionRevoker.reconcile(identity.pk, "enable", preview("enable", identity), None)
    identity.refresh_from_db()
    assert identity.disabled_at is None
    assert identity.session_version == 3
    assert not Session.objects.filter(user_id=str(identity.user_id)).exists()
    assert Session.objects.filter(user_id=str(other.user_id)).exists()
    assert Invitation.objects.filter(close_reason=Invitation.CloseReason.REVOKED).count() == 2

    late.save()
    assert Session.objects.get(pk=late.session_key).get_decoded()["sso_session_version"] != identity.session_version


def test_verified_email_change_commits_revocation(principal):
    identity = IdentityService.resolve(principal)
    session_store(identity).save()
    with pytest.raises(SSOError, match="LINK_REQUIRED"):
        IdentityService.resolve(replace(principal, email="changed@corp.example"))
    identity.refresh_from_db()
    assert identity.disabled_at is not None
    assert identity.session_version == 2
    assert not Session.objects.filter(user_id=str(identity.user_id)).exists()
    assert identity.user.email == principal.email

    email = "changed@corp.example"
    SessionRevoker.reconcile(identity.pk, "change-email", preview("change-email", identity, "--email", email), email)
    assert IdentityService.resolve(replace(principal, email=email)).pk == identity.pk


def test_reassigned_address_requires_retirement(principal):
    identity = IdentityService.resolve(principal)
    new_owner = replace(principal, object_id=uuid4())
    existing_session = session_store(identity)
    existing_session.save()
    with pytest.raises(SSOError, match="LINK_REQUIRED"):
        IdentityService.resolve(new_owner)
    identity.refresh_from_db()
    assert identity.disabled_at is None
    assert Session.objects.filter(pk=existing_session.session_key).exists()

    SessionRevoker.disable(identity.pk, "operator_disabled", "operator")
    SessionRevoker.reconcile(identity.pk, "retire-email", preview("retire-email", identity), None)
    identity.refresh_from_db()
    assert identity.disabled_at is not None
    assert identity.user.email.endswith(".invalid")
    assert IdentityService.resolve(new_owner).user_id != identity.user_id


def test_change_email_rechecks_preview(principal):
    identity = IdentityService.resolve(principal)
    email = "changed@corp.example"
    token = preview("change-email", identity, "--email", email)
    SessionRevoker.disable(identity.pk, "operator_disabled", "operator")
    with pytest.raises(CommandError, match="conflict"):
        call_command("sso_identity", "change-email", str(identity.pk), "--email", email, "--apply", "--expected", token)
    identity.refresh_from_db()
    assert identity.user.email == principal.email
    assert identity.disabled_at is not None


def test_change_email_rechecks_destination(principal):
    identity = IdentityService.resolve(principal)
    email = "changed@corp.example"
    token = preview("change-email", identity, "--email", email)
    IdentityService.resolve(replace(principal, object_id=uuid4(), email=email))

    with pytest.raises(CommandError, match="conflict"):
        call_command("sso_identity", "change-email", str(identity.pk), "--email", email, "--apply", "--expected", token)
    identity.refresh_from_db()
    assert identity.user.email == principal.email
    assert identity.disabled_at is None
    assert identity.session_version == 1
