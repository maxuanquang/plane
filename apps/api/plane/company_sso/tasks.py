# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import logging
from uuid import UUID

from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMessage, get_connection
from django.core.validators import validate_email
from django.db import DEFAULT_DB_ALIAS
from django.db.models.functions import Lower, Trim
from django.utils import timezone

from plane.license.utils.instance_value import get_email_configuration

from .invitations import InvitationService
from .mail import legacy_mail_enabled, valid_delivery_version
from .models import Invitation

logger = logging.getLogger("plane.worker")


def enqueue_invitation(invitation_id: str, session_version: int) -> None:
    try:
        send_invitation.delay(invitation_id, session_version)
    except Exception:
        logger.warning("Company SSO invitation mail could not be queued")


@shared_task(ignore_result=True)
def send_invitation(invitation_id: str, session_version: int | None = None) -> None:
    if legacy_mail_enabled() or not valid_delivery_version(session_version):
        return
    try:
        invitation_id = UUID(invitation_id)
    except (ValueError, TypeError, AttributeError):
        return

    try:
        host, user, password, port, tls, ssl, sender = get_email_configuration()
        if not host:
            return
        connection = get_connection(
            host=host, port=int(port), username=user, password=password, use_tls=tls == "1", use_ssl=ssl == "1"
        )
        config = settings.SSO_CONFIG
        candidates = Invitation.objects.using(DEFAULT_DB_ALIAS).filter(
            pk=invitation_id, invitee__session_version=session_version
        )
        recipient = (
            InvitationService(config)
            .available(candidates, timezone.now())
            .annotate(recipient_email=Lower(Trim("invitee__user__email")))
            .exclude(recipient_email__endswith=".invalid")
            .values_list("recipient_email", flat=True)
            .first()
        )
        if recipient:
            validate_email(recipient)
            EmailMessage(
                subject="You have an invitation in Plane",
                body=f"Sign in to Plane to view your invitations:\n{config.web_url}/invitations",
                from_email=sender,
                to=[recipient],
                connection=connection,
            ).send()
    except Exception:
        logger.warning("Company SSO invitation mail could not be sent")
