# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import re
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit
from uuid import UUID

from django.core.exceptions import ImproperlyConfigured

_DOMAIN_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_PATH = re.compile(r"custom(?:\.[A-Za-z0-9_-]+)+")


def _domain(value: str, name: str) -> str:
    domain = value.lower()
    if len(domain) > 253 or "." not in domain or not all(_DOMAIN_LABEL.fullmatch(label) for label in domain.split(".")):
        raise ImproperlyConfigured(f"{name} must be an exact DNS name")
    return domain


def _https_origin(value: str, name: str) -> str:
    try:
        parsed = urlsplit(value)
        if (
            not value.startswith("https://")
            or any(char.isspace() or char in "\\?#" or ord(char) < 32 for char in value)
            or not parsed.hostname
            or parsed.username is not None
            or parsed.path not in ("", "/")
            or parsed.netloc.endswith(":")
            or parsed.port == 0
        ):
            raise ValueError
    except ValueError:
        raise ImproperlyConfigured(f"{name} must be a fixed HTTPS origin") from None
    _domain(parsed.hostname, name)
    return value.rstrip("/")


def _claim_path(value: str, name: str) -> tuple[str, ...]:
    if not _PATH.fullmatch(value):
        raise ImproperlyConfigured(f"{name} must be a dotted path under custom")
    return tuple(value.split("."))


@dataclass(frozen=True)
class SSOConfig:
    mode: str
    access_issuer: str = ""
    access_aud: str = ""
    web_url: str = ""
    entra_tenant_id: UUID | None = None
    company_email_domain: str = ""
    access_tid_path: tuple[str, ...] = ()
    access_oid_path: tuple[str, ...] = ()

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "SSOConfig":
        expected = env.get("SSO_EXPECTED_MODE")
        if expected is not None and (expected not in ("off", "required") or env.get("SSO_MODE") != expected):
            raise ImproperlyConfigured("SSO_MODE must explicitly match SSO_EXPECTED_MODE")
        mode = env.get("SSO_MODE", "off")
        if mode == "off":
            return cls(mode)
        if mode != "required":
            raise ImproperlyConfigured("SSO_MODE must be off or required")

        access_aud = env.get("ACCESS_AUD", "")
        if not access_aud or any(char.isspace() or ord(char) < 32 for char in access_aud):
            raise ImproperlyConfigured("ACCESS_AUD must identify the Plane application")
        try:
            tenant_id = UUID(env.get("ENTRA_TENANT_ID", ""))
        except ValueError:
            raise ImproperlyConfigured("ENTRA_TENANT_ID must be a UUID") from None

        tid_path = _claim_path(env.get("ACCESS_TID_PATH", ""), "ACCESS_TID_PATH")
        oid_path = _claim_path(env.get("ACCESS_OID_PATH", ""), "ACCESS_OID_PATH")
        if tid_path == oid_path:
            raise ImproperlyConfigured("ACCESS_TID_PATH and ACCESS_OID_PATH must differ")

        return cls(
            mode=mode,
            access_issuer=_https_origin(env.get("ACCESS_ISSUER", ""), "ACCESS_ISSUER"),
            access_aud=access_aud,
            web_url=_https_origin(env.get("WEB_URL", ""), "WEB_URL"),
            entra_tenant_id=tenant_id,
            company_email_domain=_domain(env.get("COMPANY_EMAIL_DOMAIN", ""), "COMPANY_EMAIL_DOMAIN"),
            access_tid_path=tid_path,
            access_oid_path=oid_path,
        )
