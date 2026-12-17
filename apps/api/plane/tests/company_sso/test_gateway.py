# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import unittest
from uuid import UUID

TENANT = "ddc78f1a-1913-447a-8569-14ef00b7b268"
OBJECT = "6c418030-60c3-4a41-b960-3cc7393f79d9"
HEADERS = {
    "X-Gateway-Issuer": f"https://login.microsoftonline.com/{TENANT}/v2.0",
    "X-Gateway-Tenant-Id": TENANT,
    "X-Gateway-Object-Id": OBJECT,
    "X-Gateway-App": "plane",
    "X-Gateway-Subject": "subject",
    "X-Gateway-Username": "Lan@corp.example",
    "X-Request-ID": "request",
}


class TestGateway(unittest.TestCase):
    def test_claims_bind_object_to_exact_tenant_and_domain(self):
        from plane.company_sso.gateway import parse_claims

        claims = parse_claims(HEADERS, TENANT, "corp.example")
        self.assertEqual(claims.object_id, UUID(OBJECT))
        self.assertEqual(claims.email, "lan@corp.example")
        for key in HEADERS:
            with self.subTest(missing=key):
                with self.assertRaises(ValueError):
                    parse_claims({**HEADERS, key: ""}, TENANT, "corp.example")
        for key, value in (
            ("X-Gateway-Tenant-Id", OBJECT),
            ("X-Gateway-Issuer", "https://untrusted.example/"),
            ("X-Gateway-App", "excel"),
            ("X-Gateway-Username", "user@other.corp.example"),
            ("X-Gateway-Username", "user@example.org@corp.example"),
            ("X-Gateway-Object-Id", "not-a-uuid"),
        ):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    parse_claims({**HEADERS, key: value}, TENANT, "corp.example")

    def test_required_deployment_fails_closed(self):
        from plane.company_sso.gateway import validate_config

        validate_config("off", "", "", "", "")
        validate_config("required", "required", TENANT, "corp.example", "https://plane.example")
        for mode, tenant, domain, web in (
            ("off", TENANT, "corp.example", "https://plane.example"),
            ("required", "", "corp.example", "https://plane.example"),
            ("required", TENANT, "", "https://plane.example"),
            ("required", TENANT, "corp.example", "http://plane.example"),
        ):
            with self.assertRaises(ValueError):
                validate_config(mode, "required", tenant, domain, web)
