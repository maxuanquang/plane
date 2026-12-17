# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from io import StringIO
from threading import Barrier
from uuid import uuid4

import pytest
from django.core.management import CommandError, call_command
from django.db import connections
from django.utils import timezone

from plane.company_sso import identity as identity_module
from plane.company_sso.access import VerifiedPrincipal
from plane.company_sso.errors import SSOError
from plane.company_sso.identity import IdentityService
from plane.company_sso.models import Identity
from plane.db.models import Profile, ProjectMember, User, WorkspaceMember

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def principal():
    return VerifiedPrincipal(uuid4(), uuid4(), "employee@corp.example", "Test Employee", timezone.now())


@pytest.fixture
def parallel_login(monkeypatch):
    gate = Barrier(2, timeout=10)
    email_exists = identity_module._email_exists

    def read_email(email):
        exists = email_exists(email)
        if not exists:
            gate.wait()
        return exists

    monkeypatch.setattr(identity_module, "_email_exists", read_email)

    def login(principal):
        try:
            return IdentityService.resolve(principal).pk
        except SSOError as error:
            return error.code
        finally:
            connections.close_all()

    def run(*principals):
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(login, principals))

    return run


def test_parallel_first_login(principal, parallel_login):
    first, second = parallel_login(principal, principal)
    assert first == second == Identity.objects.get().pk

    identity = Identity.objects.get()
    profile = Profile.objects.get(user_id=identity.user_id)
    assert profile.is_onboarded
    assert profile.onboarding_step["profile_complete"]
    assert profile.last_workspace_id is None
    assert identity.user.is_email_verified
    assert not identity.user.has_usable_password()
    assert not WorkspaceMember.objects.exists()
    assert not ProjectMember.objects.exists()


@pytest.mark.parametrize(
    "change",
    [{"object_id": uuid4()}, {"tenant_id": uuid4()}, {"email": "other@corp.example"}],
)
def test_parallel_login_conflict(principal, parallel_login, change):
    results = parallel_login(principal, replace(principal, **change))
    assert set(results) == {Identity.objects.get().pk, "LINK_REQUIRED"}
    assert User.objects.count() == 1
    assert Profile.objects.count() == 1


@pytest.mark.parametrize("active", [True, False])
def test_existing_email_requires_explicit_link(principal, active):
    user = User.objects.create(username="legacy", email=principal.email, is_active=active)
    User.objects.filter(pk=user.pk).update(email=principal.email.upper())
    with pytest.raises(SSOError, match="LINK_REQUIRED"):
        IdentityService.resolve(principal)
    assert not Identity.objects.exists()


@pytest.mark.parametrize("flags", [{"is_active": False}, {"is_bot": True}])
def test_ineligible_user_is_denied(principal, flags):
    user = User.objects.create(username="legacy", email=principal.email, **flags)
    Identity.objects.create(user=user, tenant_id=principal.tenant_id, object_id=principal.object_id)
    with pytest.raises(SSOError, match="ACCESS_DENIED"):
        IdentityService.resolve(principal)
    assert IdentityService.link(user.pk, principal.tenant_id, principal.object_id, expected=None) == "conflict"


def test_link_preserves_account_and_custom_name(principal):
    user = User.objects.create_user("legacy", principal.email, password="test-password", display_name="Custom")
    args = (user.pk, principal.tenant_id, principal.object_id)
    preview = IdentityService.link(*args, expected=None)
    status, expected = preview.split()
    assert status == "new"
    assert not Identity.objects.exists()
    assert IdentityService.link(*args, expected=expected) == "new"
    assert IdentityService.link(*args, expected=expected) == "conflict"
    status, expected = IdentityService.link(*args, expected=None).split()
    assert status == "unchanged"
    assert IdentityService.link(*args, expected=expected) == "unchanged"

    assert IdentityService.resolve(principal).user_id == user.pk
    user.refresh_from_db()
    assert user.display_name == "Custom"
    assert (user.first_name, user.last_name) == ("Test", "Employee")
    assert user.check_password("test-password")


def test_changed_email_stops_existing_identity(principal):
    identity = IdentityService.resolve(principal)
    with pytest.raises(SSOError, match="LINK_REQUIRED"):
        IdentityService.resolve(replace(principal, email="different@corp.example"))
    identity.refresh_from_db()
    assert identity.user.email == principal.email
    assert Identity.objects.count() == 1


def test_command_requires_fresh_preview(principal):
    user = User.objects.create(username="legacy", email=principal.email)
    args = ("link", str(user.pk), str(principal.tenant_id), str(principal.object_id), "--operator-id", str(uuid4()))
    output = StringIO()
    call_command("sso_identity", *args, stdout=output)
    details = json.loads(output.getvalue())
    assert details["status"] == "new"
    assert details["state"] == "unlinked"
    assert details["user_id"] == str(user.pk)
    assert details["object_id"] == str(principal.object_id)
    assert details["tenant_id"] == str(principal.tenant_id)
    assert not Identity.objects.exists()
    User.objects.filter(pk=user.pk).update(email="other@corp.example")
    with pytest.raises(CommandError, match="conflict"):
        call_command(
            "sso_identity", *args, "--apply", "--request-id", details["request_id"], "--expected", details["expected"]
        )
    assert not Identity.objects.exists()
    output = StringIO()
    call_command("sso_identity", *args, stdout=output)
    details = json.loads(output.getvalue())
    call_command(
        "sso_identity",
        *args,
        "--apply",
        "--request-id",
        details["request_id"],
        "--expected",
        details["expected"],
        stdout=StringIO(),
    )
    assert Identity.objects.get().user_id == user.pk
