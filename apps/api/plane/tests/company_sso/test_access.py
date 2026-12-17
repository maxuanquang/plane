# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import UTC, datetime
from uuid import UUID

import pytest
from django.core.exceptions import ImproperlyConfigured

from plane.company_sso.config import SSOConfig
from plane.company_sso.errors import SSOError

from .conftest import OBJECT_ID, TENANT_ID


def assert_error(call, code="INVALID_ASSERTION", status=401):
    with pytest.raises(SSOError, match=code) as error:
        call()
    assert error.value.code == code
    assert error.value.status == status


def test_principal(verifier, signed, clock):
    principal = verifier.verify(signed(email=" A@CORP.EXAMPLE ", upn="a@other.example", name="Test User"))
    assert principal.email == "a@corp.example"
    assert principal.tenant_id == UUID(TENANT_ID)
    assert principal.object_id == UUID(OBJECT_ID)
    assert principal.display_name == "Test User"
    assert principal.expires_at == datetime.fromtimestamp(clock.now + 300, UTC)


@pytest.mark.parametrize(
    "overrides",
    [
        {"email": "a@sub.corp.example"},
        {"email": "a@corp.example.attacker.example"},
        {"email": "@corp.example"},
        {"type": "service"},
        {"sub": ""},
        {"iss": "https://other.example"},
        {"aud": ["ssh-test"]},
        {"custom": {"identity": {"tid": TENANT_ID, "oid": "bad"}}},
        {"custom": {"identity": {"tid": OBJECT_ID, "oid": OBJECT_ID}}},
        {"custom": {"identity": {"tid": TENANT_ID}, "oid": OBJECT_ID}},
        {"custom": {"identity": [{"tid": TENANT_ID, "oid": OBJECT_ID}]}},
    ],
)
def test_invalid_claims(verifier, signed, overrides):
    assert_error(lambda: verifier.verify(signed(**overrides)))


@pytest.mark.parametrize("claim", ["iss", "aud", "type", "sub", "exp", "iat", "email", "custom"])
def test_omitted_claims(verifier, signed, claim):
    assert_error(lambda: verifier.verify(signed(omit=(claim,))))


def test_bad_signature(verifier, signed):
    assert_error(lambda: verifier.verify(signed(signer="second")))


def test_time_boundaries(verifier, signed, clock):
    assert verifier.verify(signed(iat=int(clock.now + 60), nbf=int(clock.now)))
    for claims in (
        {"iat": int(clock.now + 61)},
        {"exp": int(clock.now)},
        {"nbf": int(clock.now + 1)},
    ):
        assert_error(lambda: verifier.verify(signed(**claims)))


def test_requires_exactly_one_header(verifier, signed):
    token = signed()
    name = "Cf-Access-Jwt-Assertion"
    assert verifier.verify_headers([(name, token)])
    for headers in ([], [(name, token), (name.lower(), token)], [(name, f"{token}, {token}")]):
        assert_error(lambda: verifier.verify_headers(headers))


def test_key_rotation_and_throttle(verifier, signed, clock, key_server, env):
    assert verifier.verify(signed())
    key_server.kids = ("first", "second")
    assert_error(lambda: verifier.verify(signed(kid="second")))
    assert len(key_server.calls) == 1
    clock.advance(30)
    assert verifier.verify(signed(kid="second"))
    assert verifier.verify(signed())
    assert key_server.calls == [env["ACCESS_ISSUER"] + "/cdn-cgi/access/certs"] * 2


def test_network_error_and_key_expiration(verifier, signed, clock, key_server):
    assert verifier.verify(signed())
    key_server.offline = True
    clock.advance(3599)
    assert verifier.verify(signed())
    assert_error(lambda: verifier.verify(signed(kid="second")))
    assert len(key_server.calls) == 2
    clock.advance(1)
    for _ in range(2):
        assert_error(lambda: verifier.verify(signed()), "IDENTITY_UNAVAILABLE", 503)
    assert len(key_server.calls) == 2
    clock.advance(29)
    assert_error(lambda: verifier.verify(signed()), "IDENTITY_UNAVAILABLE", 503)
    assert len(key_server.calls) == 3


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("SSO_MODE", "optional"),
        ("ACCESS_ISSUER", "http://team.example"),
        ("ACCESS_ISSUER", "https://team.example/not-origin"),
        ("WEB_URL", "https://user@plane.example"),
        ("ACCESS_AUD", ""),
        ("COMPANY_EMAIL_DOMAIN", "*.corp.example"),
        ("ENTRA_TENANT_ID", "bad"),
        ("ACCESS_TID_PATH", "tid"),
        ("ACCESS_TID_PATH", "custom.identity.oid"),
        ("ACCESS_TID_PATH", "custom.identity[0].tid"),
    ],
)
def test_invalid_config(env, key, value):
    with pytest.raises(ImproperlyConfigured):
        SSOConfig.from_env({**env, key: value})


def test_off_by_default():
    assert SSOConfig.from_env({}).mode == "off"


def test_http_redirect_is_rejected(monkeypatch):
    import httpx

    from plane.company_sso import access

    calls = []
    url = "https://team.example/cdn-cgi/access/certs"

    def redirect(request):
        calls.append(str(request.url))
        return httpx.Response(302, headers={"Location": "https://other.example/keys"})

    client = httpx.AsyncClient
    monkeypatch.setattr(
        access.httpx, "AsyncClient", lambda **options: client(transport=httpx.MockTransport(redirect), **options)
    )
    with pytest.raises(OSError):
        access._fetch_keys(url)
    assert calls == [url]


def test_http_deadline_cancels_slow_response_body(monkeypatch):
    import asyncio

    import httpx

    from plane.company_sso import access

    closed = []

    class SlowBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            for _ in range(10):
                await asyncio.sleep(0.01)
                yield b" "

        async def aclose(self):
            closed.append(True)

    def respond(request):
        return httpx.Response(200, stream=SlowBody())

    client = httpx.AsyncClient
    monkeypatch.setattr(
        access.httpx, "AsyncClient", lambda **options: client(transport=httpx.MockTransport(respond), **options)
    )
    monkeypatch.setattr(access, "_FETCH_TIMEOUT", 0.05)
    with pytest.raises(TimeoutError):
        access._fetch_keys("https://team.example/cdn-cgi/access/certs")
    assert closed == [True]


def test_concurrent_verifiers_share_a_refresh(env, clock, signed, key_server):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from plane.company_sso.access import AccessVerifier

    cache = {}
    config = SSOConfig.from_env(env)
    gate = Barrier(2)

    def verify():
        verifier = AccessVerifier(
            config,
            fetch_keys=key_server.fetch,
            clock=lambda: clock.now,
            monotonic=lambda: clock.elapsed,
            key_cache=cache,
        )
        gate.wait(timeout=2)
        return verifier.verify(signed())

    with ThreadPoolExecutor(max_workers=2) as workers:
        first, second = workers.submit(verify), workers.submit(verify)
        assert first.result(timeout=3) == second.result(timeout=3)
    assert len(key_server.calls) == 1


def test_timed_out_fetch_does_not_block_recovery(monkeypatch, env, clock, signed, key_server):
    from threading import Event

    from plane.company_sso import access

    started = Event()
    release = Event()
    calls = []

    def stalled_fetch(url):
        calls.append(url)
        if len(calls) == 1:
            started.set()
            release.wait(timeout=3)
            return {"keys": []}
        return key_server.fetch(url)

    monkeypatch.setattr(access, "_FETCH_TIMEOUT", 0.05)
    verifier = access.AccessVerifier(
        SSOConfig.from_env(env),
        fetch_keys=stalled_fetch,
        clock=lambda: clock.now,
        monotonic=lambda: clock.elapsed,
        key_cache={},
    )
    try:
        assert_error(lambda: verifier.verify(signed()), "IDENTITY_UNAVAILABLE", 503)
        assert started.wait(timeout=1)
        clock.advance(29)
        assert_error(lambda: verifier.verify(signed()), "IDENTITY_UNAVAILABLE", 503)
        assert len(calls) == 1
        clock.advance(1)
        assert verifier.verify(signed())
        assert len(calls) == 2
    finally:
        release.set()
    assert verifier.verify(signed())
    assert len(calls) == 2
