# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import asyncio
import math
import re
import time
from collections.abc import Callable, Iterable
from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import Lock, Thread
from uuid import UUID

import jwt
import httpx
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from .config import SSOConfig
from .errors import SSOError

_ASSERTION_HEADER = "cf-access-jwt-assertion"
_COMPACT_JWT = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
_KEY_TTL = 3600
_REFRESH_INTERVAL = 30
_FETCH_TIMEOUT = 3
_REQUIRED_CLAIMS = ("iss", "aud", "type", "sub", "exp", "iat", "email", "custom")


@dataclass(frozen=True)
class VerifiedPrincipal:
    tenant_id: UUID
    object_id: UUID
    email: str
    display_name: str | None
    expires_at: datetime


@dataclass
class _IssuerKeys:
    lock: Lock = field(default_factory=Lock)
    keys: dict[str, tuple[RSAPublicKey, float]] = field(default_factory=dict)
    last_attempt: float = -math.inf
    failed: bool = False


_ISSUER_KEYS: dict[str, _IssuerKeys] = {}
_ISSUER_LOCK = Lock()


def _fetch_keys(url: str) -> object:
    return asyncio.run(_fetch_keys_with_deadline(url))


async def _fetch_keys_with_deadline(url: str) -> object:
    # Unlike the HTTP client's inactivity timeout, this includes DNS, headers,
    # and the complete response body in one elapsed deadline.
    async with asyncio.timeout(_FETCH_TIMEOUT):
        async with httpx.AsyncClient(follow_redirects=False, timeout=_FETCH_TIMEOUT) as client:
            response = await client.get(url)
            if response.status_code != 200:
                raise OSError("Access key endpoint returned an unexpected status")
            return response.json()


def _parse_keys(payload: object) -> dict[str, RSAPublicKey]:
    if not isinstance(payload, dict) or not isinstance(payload.get("keys"), list):
        raise ValueError("Invalid Access key set")

    keys = {}
    for entry in payload["keys"]:
        if not isinstance(entry, dict):
            raise ValueError("Invalid Access key")
        if entry.get("kty") != "RSA" or entry.get("alg", "RS256") != "RS256" or entry.get("use", "sig") != "sig":
            continue
        kid = entry.get("kid")
        if not isinstance(kid, str) or not kid.strip() or kid in keys:
            raise ValueError("Invalid Access key identifier")
        key = jwt.PyJWK.from_dict(entry, algorithm="RS256").key
        if not isinstance(key, RSAPublicKey) or key.key_size < 2048:
            raise ValueError("Invalid Access public key")
        keys[kid] = key
    return keys


def _uuid_claim(claims: dict, path: tuple[str, ...]) -> UUID:
    value = claims
    for component in path:
        if not isinstance(value, dict) or component not in value:
            raise ValueError("Missing identity claim")
        value = value[component]
    if not isinstance(value, str):
        raise ValueError("Invalid identity claim")
    return UUID(value)


def _numeric_date(value: object) -> int | float:
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError("Invalid NumericDate")
    return value


class AccessVerifier:
    def __init__(
        self,
        config: SSOConfig,
        *,
        fetch_keys: Callable[[str], object] = _fetch_keys,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
        key_cache: dict[str, _IssuerKeys] | None = None,
    ):
        self.config = config
        self._fetch_keys = fetch_keys
        self._clock = clock
        self._monotonic = monotonic
        cache = _ISSUER_KEYS if key_cache is None else key_cache
        with _ISSUER_LOCK:
            self._issuer_keys = cache.setdefault(config.access_issuer, _IssuerKeys())

    def verify_headers(self, headers: Iterable[tuple[str | bytes, str | bytes]]) -> VerifiedPrincipal:
        assertions = [
            value for name, value in headers if name.lower() in (_ASSERTION_HEADER, b"cf-access-jwt-assertion")
        ]
        if len(assertions) != 1:
            raise SSOError("INVALID_ASSERTION", 401)
        assertion = assertions[0]
        if isinstance(assertion, bytes):
            try:
                assertion = assertion.decode("ascii")
            except UnicodeError:
                raise SSOError("INVALID_ASSERTION", 401) from None
        return self.verify(assertion)

    def verify(self, assertion: str) -> VerifiedPrincipal:
        if self.config.mode != "required" or not isinstance(assertion, str) or not _COMPACT_JWT.fullmatch(assertion):
            raise SSOError("INVALID_ASSERTION", 401)
        try:
            header = jwt.get_unverified_header(assertion)
            kid = header.get("kid")
            if header.get("alg") != "RS256" or not isinstance(kid, str) or not kid.strip():
                raise ValueError("Invalid signing header")
            claims = jwt.decode(
                assertion,
                self._key(kid),
                algorithms=["RS256"],
                audience=self.config.access_aud,
                issuer=self.config.access_issuer,
                # The injected clock applies the allowed skew to iat alone.
                options={"require": _REQUIRED_CLAIMS, "verify_exp": False, "verify_iat": False, "verify_nbf": False},
            )
            return self._principal(claims)
        except (jwt.PyJWTError, ValidationError, ValueError, OverflowError, OSError):
            raise SSOError("INVALID_ASSERTION", 401) from None

    def _principal(self, claims: dict) -> VerifiedPrincipal:
        if claims["type"] != "app" or not claims["sub"].strip():
            raise ValueError("Invalid application identity")
        now = self._clock()
        exp = _numeric_date(claims["exp"])
        if (
            exp <= now
            or _numeric_date(claims["iat"]) > now + 60
            or ("nbf" in claims and _numeric_date(claims["nbf"]) > now)
        ):
            raise ValueError("Invalid assertion dates")

        tenant_id = _uuid_claim(claims, self.config.access_tid_path)
        object_id = _uuid_claim(claims, self.config.access_oid_path)
        if not isinstance(claims["email"], str) or tenant_id != self.config.entra_tenant_id:
            raise ValueError("Invalid company identity")
        email = claims["email"].lower().strip()
        validate_email(email)
        if email.rsplit("@", 1)[-1] != self.config.company_email_domain:
            raise ValueError("Invalid company email domain")
        name = claims.get("name")
        return VerifiedPrincipal(
            tenant_id,
            object_id,
            email,
            name.strip() or None if isinstance(name, str) else None,
            datetime.fromtimestamp(exp, UTC),
        )

    def _key(self, kid: str) -> RSAPublicKey:
        state = self._issuer_keys
        with state.lock:
            now = self._monotonic()
            cached = state.keys.get(kid)
            if cached is not None and cached[1] > now:
                return cached[0]
            if now - state.last_attempt >= _REFRESH_INTERVAL:
                state.last_attempt = now
                try:
                    keys = self._refresh()
                except (OSError, ValueError, jwt.PyJWTError, httpx.HTTPError):
                    state.failed = True
                else:
                    expires = self._monotonic() + _KEY_TTL
                    state.keys = {key_id: (key, expires) for key_id, key in keys.items()}
                    state.failed = False
                    if kid in keys:
                        return keys[kid]
            if state.failed and not any(exp > self._monotonic() for _, exp in state.keys.values()):
                raise SSOError("IDENTITY_UNAVAILABLE", 503)
            raise SSOError("INVALID_ASSERTION", 401)

    def _refresh(self) -> dict[str, RSAPublicKey]:
        # A timed-out attempt cannot publish its result or hold the issuer lock.
        # The next attempt can start after the refresh interval even if cleanup stalls.
        pending: Future[dict[str, RSAPublicKey]] = Future()
        url = f"{self.config.access_issuer}/cdn-cgi/access/certs"

        def fetch():
            try:
                pending.set_result(_parse_keys(self._fetch_keys(url)))
            except Exception as error:
                pending.set_exception(error)

        Thread(target=fetch, daemon=True).start()
        return pending.result(timeout=_FETCH_TIMEOUT)
