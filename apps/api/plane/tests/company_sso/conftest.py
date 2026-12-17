# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
from dataclasses import replace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import Client
from jwt.algorithms import RSAAlgorithm

from plane.company_sso.invitations import InvitationService
from plane.company_sso.models import Identity
from plane.company_sso.scopes import Scope
from plane.db.models import User, WorkspaceMember, Project, ProjectMember
from plane.company_sso.access import AccessVerifier
from plane.company_sso.config import SSOConfig

TENANT_ID = "a673426d-06c2-4b81-8701-f92491e745e0"
OBJECT_ID = "e5767814-f919-4135-854d-5dee426c19ac"


@pytest.fixture
def env():
    return {
        "SSO_MODE": "required",
        "ACCESS_ISSUER": "https://team.example",
        "ACCESS_AUD": "plane-test",
        "WEB_URL": "https://plane.example",
        "ENTRA_TENANT_ID": TENANT_ID,
        "COMPANY_EMAIL_DOMAIN": "corp.example",
        "ACCESS_TID_PATH": "custom.identity.tid",
        "ACCESS_OID_PATH": "custom.identity.oid",
    }


class Clock:
    now = 1_800_000_000.0
    elapsed = 0.0

    def advance(self, seconds):
        self.now += seconds
        self.elapsed += seconds


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture(scope="session")
def private_keys():
    return {kid: rsa.generate_private_key(public_exponent=65537, key_size=2048) for kid in ("first", "second")}


class KeyServer:
    kids = ("first",)
    offline = False

    def __init__(self, private_keys):
        self.private_keys = private_keys
        self.calls = []

    def fetch(self, url):
        self.calls.append(url)
        if self.offline:
            raise OSError("Unavailable")
        return {
            "keys": [
                {
                    **json.loads(RSAAlgorithm.to_jwk(self.private_keys[kid].public_key())),
                    "kid": kid,
                    "alg": "RS256",
                }
                for kid in self.kids
            ],
        }


@pytest.fixture
def key_server(private_keys):
    return KeyServer(private_keys)


@pytest.fixture
def verifier(env, key_server, clock):
    return AccessVerifier(
        SSOConfig.from_env(env),
        fetch_keys=key_server.fetch,
        clock=lambda: clock.now,
        monotonic=lambda: clock.elapsed,
        key_cache={},
    )


@pytest.fixture
def signed(private_keys, clock, env):
    def sign(*, kid="first", signer=None, omit=(), **overrides):
        claims = {
            "iss": env["ACCESS_ISSUER"],
            "aud": [env["ACCESS_AUD"]],
            "type": "app",
            "sub": "test-subject",
            "iat": int(clock.now),
            "exp": int(clock.now + 300),
            "email": "a@corp.example",
            "custom": {"identity": {"tid": TENANT_ID, "oid": OBJECT_ID}},
            **overrides,
        }
        for claim in omit:
            claims.pop(claim)
        return jwt.encode(claims, private_keys[signer or kid], algorithm="RS256", headers={"kid": kid})

    return sign


@pytest.fixture
def csrf_client():
    return Client(enforce_csrf_checks=True)


@pytest.fixture
def service(env):
    return InvitationService(SSOConfig.from_env(env))


@pytest.fixture
def accounts(service):
    return [
        Identity.objects.create(
            user=User.objects.create(username=name, email=f"{name}@corp.example"),
            tenant_id=service.config.entra_tenant_id,
            object_id=uuid4(),
        )
        for name in ("admin", "a")
    ]


@pytest.fixture
def scope(workspace, accounts):
    WorkspaceMember.objects.update_or_create(workspace=workspace, member=accounts[0].user, defaults={"role": 20})
    return Scope(workspace_id=workspace.pk, slug=workspace.slug)


@pytest.fixture
def invite(service, accounts, scope):
    return service.issue(accounts[0], scope, [{"email": " A@corp.example ", "role": 15}])[0]


@pytest.fixture
def project_scope(accounts, scope, workspace):
    project = Project.objects.create(name="Project", identifier="EX", workspace=workspace)
    ProjectMember.objects.update_or_create(project=project, member=accounts[0].user, defaults={"role": 20})
    return replace(scope, project_id=project.pk)
