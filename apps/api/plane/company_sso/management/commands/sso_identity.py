# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
from os import geteuid
from uuid import UUID, uuid4

from django.core.management.base import BaseCommand, CommandError

from plane.company_sso.audit import audit_event
from plane.company_sso.identity import IdentityService
from plane.company_sso.revocation import ReconciliationConfirmation, ReconciliationConflict, SessionRevoker


class Command(BaseCommand):
    help = "Preview or apply administrative SSO identity changes."

    def add_arguments(self, parser):
        actions = parser.add_subparsers(dest="action", required=True)
        link = actions.add_parser("link")
        link.add_argument("user_id", type=UUID)
        link.add_argument("tenant_id", type=UUID)
        link.add_argument("object_id", type=UUID)
        for action in ("disable", "enable", "change-email", "retire-email"):
            operation = actions.add_parser(action)
            operation.add_argument("identity_id", type=UUID)
            operation.add_argument(
                "--tenant-id", required=True, type=UUID, help="Independently verified Entra tenant UUID."
            )
            operation.add_argument(
                "--object-id", required=True, type=UUID, help="Independently verified Entra object UUID."
            )
            if action == "change-email":
                operation.add_argument("--email", required=True)
            self._add_confirmation(operation)
        self._add_confirmation(link)

    @staticmethod
    def _add_confirmation(parser):
        parser.add_argument(
            "--operator-id",
            required=True,
            type=UUID,
            help="Internal operator UUID from the authorized SSH workflow.",
        )
        parser.add_argument(
            "--request-id", type=UUID, help="Request UUID printed in the preview. Required with --apply."
        )
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--expected", help="Verification token printed with the preview status.")

    def handle(self, *args, **options):
        expected = options["expected"]
        if options["apply"] != bool(expected):
            raise CommandError("--apply and --expected must be supplied together.")
        action = options["action"]
        if expected and options["request_id"] is None:
            raise CommandError("--apply requires the preview --request-id.")
        confirmation = ReconciliationConfirmation(
            tenant_id=options["tenant_id"],
            object_id=options["object_id"],
            operator_id=options["operator_id"],
            request_id=options["request_id"] or uuid4(),
        )
        identity_id = options.get("identity_id")
        user_id = options.get("user_id")
        email = options.get("email")
        try:
            if action == "link":
                result = IdentityService.link(
                    user_id,
                    confirmation.tenant_id,
                    confirmation.object_id,
                    expected=expected,
                    confirmation=confirmation,
                )
                if result == "conflict":
                    raise ReconciliationConflict("conflict")
                return json.dumps(result, default=str) if expected is None else result
            if expected is None:
                return json.dumps(
                    SessionRevoker.preview(identity_id, action, email, confirmation=confirmation), default=str
                )
            SessionRevoker.reconcile(identity_id, action, expected, email, confirmation=confirmation)
        except ReconciliationConflict as error:
            if options["apply"]:
                audit_event(
                    action=action,
                    reason="reconciliation_conflict",
                    result="conflict",
                    request_id=confirmation.request_id,
                    identity_id=identity_id,
                    user_id=user_id,
                    operator_id=confirmation.operator_id,
                    operator_uid=geteuid(),
                )
                raise CommandError("conflict") from error
            return "conflict"
        return "applied"
