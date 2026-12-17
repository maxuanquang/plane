# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
from os import geteuid
from uuid import UUID, uuid4

from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, connections, transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from plane.company_sso.audit import audit_event
from plane.company_sso.models import Invitation
from .sso_preflight import invitation_sets


class Command(BaseCommand):
    help = "Preview closure of all outstanding invitations from one source during an access freeze."

    def add_arguments(self, parser):
        parser.add_argument("--source", required=True, choices=("legacy", "sso"))
        parser.add_argument("--operator-id", required=True, type=UUID)
        parser.add_argument("--request-id", type=UUID)
        parser.add_argument("--expected")
        parser.add_argument("--apply", action="store_true")

    @transaction.atomic(using=DEFAULT_DB_ALIAS)
    def handle(self, *args, **options):
        source = options["source"]
        operator_id = options["operator_id"]
        apply = options["apply"]
        request_id = options["request_id"]
        expected = options["expected"]
        if apply and not (expected and request_id):
            raise CommandError("Apply requires --expected and --request-id from preview.")
        if not apply and (expected is not None or request_id is not None):
            raise CommandError("Use --apply to confirm a preview.")
        request_id = request_id or uuid4()
        sets = invitation_sets(source)
        if apply:
            # An exclusive writer lock covers new rows too, including a previously empty set.
            db = connections[DEFAULT_DB_ALIAS]
            tables = ", ".join(db.ops.quote_name(q.model._meta.db_table) for q in sets)
            with db.cursor() as cursor:
                cursor.execute(f"LOCK TABLE {tables} IN SHARE ROW EXCLUSIVE MODE NOWAIT")
        signature = salted_hmac("sso-close", f"{source}:{operator_id}:{geteuid()}:{request_id}", algorithm="sha256")
        count = 0
        for query in sets:
            signature.update(query.model._meta.label.encode())
            for row in query.order_by("pk").values().iterator():
                signature.update(json.dumps(row, sort_keys=True, default=str).encode())
                count += 1
        token = signature.hexdigest()
        if not apply:
            return json.dumps(dict(count=count, request_id=str(request_id), expected=token))
        if not constant_time_compare(token, expected):
            raise CommandError("Preview changed. Review again.")
        now = timezone.now()
        changes = (
            dict(deleted_at=now, updated_at=now)
            if source == "legacy"
            else dict(closed_at=now, close_reason=Invitation.CloseReason.REVOKED)
        )
        if sum(q.update(**changes) for q in sets) != count:
            raise CommandError("Unexpected closure count.")
        audit_event(
            action="close_invitations",
            reason=source,
            result="applied",
            request_id=request_id,
            operator_id=operator_id,
            operator_uid=geteuid(),
        )
        return json.dumps(dict(closed=count, request_id=str(request_id)))
