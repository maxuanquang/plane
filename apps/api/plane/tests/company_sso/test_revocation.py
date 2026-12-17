# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
from dataclasses import replace
from datetime import timedelta
from io import StringIO
from os import geteuid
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
    args = (
        action,
        str(identity.pk),
        "--tenant-id",
        str(identity.tenant_id),
        "--object-id",
        str(identity.object_id),
        "--operator-id",
        str(uuid4()),
        *options,
    )
    output = StringIO()
    call_command("sso_identity", *args, stdout=output)
    details = json.loads(output.getvalue())
    assert details["status"] == "ready"
    return (*args, "--apply", "--request-id", details["request_id"], "--expected", details["expected"]), details


def apply(args):
    call_command("sso_identity", *args, stdout=StringIO())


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
    apply(preview("enable", identity)[0])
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
    apply(preview("change-email", identity, "--email", email)[0])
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
    apply(preview("retire-email", identity)[0])
    identity.refresh_from_db()
    assert identity.disabled_at is not None
    assert identity.user.email.endswith(".invalid")
    assert IdentityService.resolve(new_owner).user_id != identity.user_id


def test_change_email_rechecks_preview(principal):
    identity = IdentityService.resolve(principal)
    email = "changed@corp.example"
    args, _ = preview("change-email", identity, "--email", email)
    SessionRevoker.disable(identity.pk, "operator_disabled", "operator")
    with pytest.raises(CommandError, match="conflict"):
        apply(args)
    identity.refresh_from_db()
    assert identity.user.email == principal.email
    assert identity.disabled_at is not None


def test_change_email_rechecks_destination(principal):
    identity = IdentityService.resolve(principal)
    email = "changed@corp.example"
    args, _ = preview("change-email", identity, "--email", email)
    IdentityService.resolve(replace(principal, object_id=uuid4(), email=email))

    with pytest.raises(CommandError, match="conflict"):
        apply(args)
    identity.refresh_from_db()
    assert identity.user.email == principal.email
    assert identity.disabled_at is None
    assert identity.session_version == 1


def test_preview_confirms_account_and_masks_destination(principal, caplog):
    identity = IdentityService.resolve(principal)
    email = "private-destination@corp.example"
    args, details = preview("change-email", identity, "--email", email)

    assert details["action"] == "change-email"
    assert details["identity_id"] == str(identity.pk)
    assert details["user_id"] == str(identity.user_id)
    assert details["tenant_id"] == str(principal.tenant_id)
    assert details["object_id"] == str(principal.object_id)
    assert details["state"] == "enabled"
    assert details["session_version"] == identity.session_version
    assert details["destination"] == "***@corp.example"
    assert email not in json.dumps(details)

    apply(args)
    record = caplog.records[-1]
    event = json.loads(record.getMessage().removeprefix("Company SSO audit "))
    assert event["utc"].endswith("+00:00")
    assert event["action"] == "change-email"
    assert event["reason"] == "administrative_reconciliation"
    assert event["result"] == "applied"
    assert event["identity_id"] == str(identity.pk)
    assert event["user_id"] == str(identity.user_id)
    assert event["operator_id"] == details["operator_id"]
    assert event["operator_uid"] == geteuid()
    assert event["request_id"] == details["request_id"]
    for sensitive in (principal.email, email, details["expected"], str(principal.object_id), str(principal.tenant_id)):
        assert sensitive not in record.getMessage()


@pytest.mark.parametrize("option", ["--operator-id", "--tenant-id", "--object-id", "--request-id"])
def test_apply_rejects_different_confirmation_reference(principal, option):
    identity = IdentityService.resolve(principal)
    args, _ = preview("disable", identity)
    changed_args = list(args)
    changed_args[changed_args.index(option) + 1] = str(uuid4())
    with pytest.raises(CommandError, match="conflict"):
        apply(changed_args)
    identity.refresh_from_db()
    assert identity.disabled_at is None
