# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from uuid import UUID

from django.core.management.base import BaseCommand, CommandError

from plane.company_sso.identity import IdentityService
from plane.company_sso.revocation import ReconciliationConflict, SessionRevoker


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
            if action == "change-email":
                operation.add_argument("--email", required=True)
            self._add_confirmation(operation)
        self._add_confirmation(link)

    @staticmethod
    def _add_confirmation(parser):
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--expected", help="Verification token printed with the preview status.")

    def handle(self, *args, **options):
        expected = options["expected"]
        if options["apply"] != bool(expected):
            raise CommandError("--apply and --expected must be supplied together.")
        action = options["action"]
        if action != "link":
            identity_id = options["identity_id"]
            email = options.get("email")
            try:
                if expected is None:
                    return f"ready {SessionRevoker.preview(identity_id, action, email)}"
                SessionRevoker.reconcile(identity_id, action, expected, email)
            except ReconciliationConflict as error:
                if options["apply"]:
                    raise CommandError("conflict") from error
                return "conflict"
            return "applied"

        result = IdentityService.link(options["user_id"], options["tenant_id"], options["object_id"], expected=expected)
        if options["apply"] and result == "conflict":
            raise CommandError("conflict")
        return result
