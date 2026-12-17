# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import re
from dataclasses import dataclass
from urllib.parse import urlsplit
from uuid import UUID


@dataclass(frozen=True)
class Claims:
    tenant_id: UUID
    object_id: UUID
    email: str


def validate_config(mode, expected, tenant, domain, web):
    if mode not in ("off", "required") or (expected and mode != expected):
        raise ValueError("Unexpected SSO_MODE")
    if mode == "required":
        origin = urlsplit(web)
        if (
            not UUID(tenant).int
            or not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", domain)
            or not origin.hostname
            or origin.scheme != "https"
            or origin.username
            or web.rstrip("/") != "https://" + origin.netloc
        ):
            raise ValueError("Invalid tenant, company domain or WEB_URL")


def parse_claims(headers, tenant, domain):
    tenant_id = UUID(headers.get("X-Gateway-Tenant-Id", ""))
    object_id = UUID(headers.get("X-Gateway-Object-Id", ""))
    email = headers.get("X-Gateway-Username", "").strip().lower()
    if (
        tenant_id != UUID(tenant)
        or not object_id.int
        or headers.get("X-Gateway-Issuer") != f"https://login.microsoftonline.com/{tenant_id}/v2.0"
        or headers.get("X-Gateway-App") != "plane"
        or not headers.get("X-Gateway-Subject", "").strip()
        or not headers.get("X-Request-ID", "").strip()
        or len(email) > 254
        or not re.fullmatch(r"[a-z0-9._%+'-]+@" + re.escape(domain), email)
    ):
        raise ValueError("Invalid gateway identity")
    return Claims(tenant_id, object_id, email)
