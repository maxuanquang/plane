# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from unittest.mock import Mock
from uuid import uuid4

import pytest
from django.core import mail
from django.db import transaction

from plane.company_sso.mail import can_deliver
from plane.company_sso.models import Invitation
from plane.company_sso.revocation import ReconciliationConfirmation, SessionRevoker
from plane.company_sso.tasks import send_invitation
from plane.db.models import User, WorkspaceMember

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture(autouse=True)
def delivery(settings, service, monkeypatch):
    settings.SSO_CONFIG = service.config
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    mail.get_connection()
    mail.outbox.clear()
    monkeypatch.setattr(
        "plane.company_sso.tasks.get_email_configuration",
        lambda: ("smtp.example", "", "", 25, "0", "0", "plane@corp.example"),
    )
    queue = Mock()
    monkeypatch.setattr(send_invitation, "delay", queue)
    return queue


def test_issue_enqueues_only_after_commit(service, accounts, scope, delivery):
    with transaction.atomic():
        invitation = service.issue(accounts[0], scope, [{"email": accounts[1].user.email, "role": 15}])[0]
        delivery.assert_not_called()
    delivery.assert_called_once_with(str(invitation.pk), accounts[1].session_version)
    send_invitation(*delivery.call_args.args)
    (message,) = mail.outbox
    assert message.to == [accounts[1].user.email]
    assert message.body.endswith("https://plane.example/invitations")
    assert str(invitation.pk) not in message.body
    assert scope.slug not in message.subject


def test_rollback_does_not_queue(service, accounts, scope, delivery):
    with transaction.atomic():
        service.issue(accounts[0], scope, [{"email": accounts[1].user.email, "role": 15}])
        transaction.set_rollback(True)
    delivery.assert_not_called()
    assert not Invitation.objects.exists()


@pytest.mark.parametrize("failure", ["broker", "smtp", "smtp_disabled"])
def test_delivery_failure_preserves_invitation(service, accounts, scope, delivery, monkeypatch, failure):
    if failure == "broker":
        delivery.side_effect = OSError("broker unavailable")
    elif failure == "smtp":
        monkeypatch.setattr("plane.company_sso.tasks.EmailMessage.send", Mock(side_effect=OSError("SMTP failed")))
    else:
        monkeypatch.setattr("plane.company_sso.tasks.get_email_configuration", lambda: (None,) * 7)
    invitation = service.issue(accounts[0], scope, [{"email": accounts[1].user.email, "role": 15}])[0]
    if failure != "broker":
        send_invitation(*delivery.call_args.args)
    assert mail.outbox == []
    assert list(service.visible(accounts[1], None)) == [invitation]


@pytest.mark.parametrize("change", ["unlock", "new_email", "invalid_email", "inviter_access", "no_version"])
def test_stale_or_unverifiable_invitation_is_not_mailed(invite, accounts, scope, delivery, change):
    inviter, recipient = accounts
    invitation_id, version = delivery.call_args.args
    if change in {"unlock", "new_email"}:
        action, address = ("enable", None) if change == "unlock" else ("change-email", "new@corp.example")
        SessionRevoker.disable(recipient.pk, "operator_disabled", str(uuid4()))
        confirmation = ReconciliationConfirmation(recipient.tenant_id, recipient.object_id, uuid4(), uuid4())
        preview = SessionRevoker.preview(recipient.pk, action, address, confirmation=confirmation)
        SessionRevoker.reconcile(recipient.pk, action, preview["expected"], address, confirmation=confirmation)
        recipient.refresh_from_db()
        assert recipient.disabled_at is None
        assert recipient.session_version > version
    elif change == "invalid_email":
        User.objects.filter(pk=recipient.user_id).update(email="retired@corp.invalid")
    elif change == "inviter_access":
        WorkspaceMember.objects.filter(workspace_id=scope.workspace_id, member_id=inviter.user_id).update(role=15)
    else:
        send_invitation(invitation_id)
        assert mail.outbox == []
        return
    send_invitation(invitation_id, version)
    assert mail.outbox == []


def test_stale_version_is_rejected_for_an_open_invitation(invite, accounts, service, delivery):
    recipient = accounts[1]
    invitation_id, queued_version = delivery.call_args.args
    recipient.session_version = queued_version + 1
    recipient.save(update_fields=["session_version"])
    assert service.visible(recipient, None).filter(pk=invite.pk).exists()

    send_invitation(invitation_id, queued_version)
    assert mail.outbox == []

    send_invitation(invitation_id, recipient.session_version)
    (message,) = mail.outbox
    assert message.to == [recipient.user.email]


def test_can_deliver_requires_exact_membership(accounts, scope, project_scope):
    inviter, recipient = accounts
    assert can_deliver(inviter.pk, inviter.session_version, project_scope)
    assert not can_deliver(recipient.pk, recipient.session_version, scope)
    assert not can_deliver(inviter.pk, None, scope)
    WorkspaceMember.objects.filter(workspace_id=scope.workspace_id, member_id=inviter.user_id).update(is_active=False)
    assert not can_deliver(inviter.pk, inviter.session_version, project_scope)


def test_legacy_workspace_mail_queued_before_sso_is_dropped(settings, monkeypatch):
    from plane.bgtasks.workspace_invitation_task import workspace_invitation
    from plane.company_sso.config import SSOConfig

    legacy_lookup = Mock(side_effect=User.DoesNotExist)
    monkeypatch.setattr(User.objects, "get", legacy_lookup)
    company_config = settings.SSO_CONFIG
    settings.SSO_CONFIG = SSOConfig("off")
    queued_legacy_args = ("a@corp.example", "workspace", "old-token", "https://plane.example", "admin@corp.example")
    workspace_invitation(*queued_legacy_args)
    legacy_lookup.assert_called_once_with(email="admin@corp.example")
    legacy_lookup.reset_mock()

    settings.SSO_CONFIG = company_config
    workspace_invitation(*queued_legacy_args)
    legacy_lookup.assert_not_called()
    assert mail.outbox == []
