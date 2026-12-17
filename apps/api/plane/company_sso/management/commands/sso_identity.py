# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from uuid import UUID

from django.core.management.base import BaseCommand, CommandError

from plane.company_sso.identity import IdentityService


class Command(BaseCommand):
    help = "Preview or apply a link for independently verified Plane user and Entra UUIDs."

    def add_arguments(self, parser):
        link = parser.add_subparsers(dest="action", required=True).add_parser("link")
        link.add_argument("user_id", type=UUID)
        link.add_argument("tenant_id", type=UUID)
        link.add_argument("object_id", type=UUID)
        link.add_argument("--apply", action="store_true")
        link.add_argument("--expected", help="Verification token printed with the preview status.")

    def handle(self, *args, **options):
        expected = options["expected"]
        if options["apply"] != bool(expected):
            raise CommandError("--apply and --expected must be supplied together.")
        result = IdentityService.link(options["user_id"], options["tenant_id"], options["object_id"], expected=expected)
        if options["apply"] and result == "conflict":
            raise CommandError("conflict")
        return result
