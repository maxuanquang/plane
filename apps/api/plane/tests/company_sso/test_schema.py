# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import timedelta
from uuid import uuid4

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.db.transaction import TransactionManagementError
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from plane.company_sso.locks import LockKeys, lock_rows
from plane.company_sso.models import Identity, Invitation
from plane.db.models import Project, User

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def identity(create_user):
    return Identity.objects.create(user=create_user, tenant_id=uuid4(), object_id=uuid4())


@pytest.fixture
def other():
    return User.objects.create(email="other@example.test", username="test-other")


@pytest.fixture
def invitee(identity, other):
    return Identity.objects.create(user=other, tenant_id=identity.tenant_id, object_id=uuid4())


@pytest.fixture
def project(workspace):
    return Project.objects.create(name="Test Project", identifier="TEST", workspace=workspace)


@pytest.fixture
def invitation_data(identity, invitee, workspace):
    now = timezone.now()
    return {
        "inviter": identity,
        "invitee": invitee,
        "workspace": workspace,
        "role": 20,
        "created_at": now,
        "expires_at": now + timedelta(days=7),
    }


def test_identity_pair_unique(identity, other):
    with pytest.raises(IntegrityError), transaction.atomic():
        Identity.objects.create(tenant_id=identity.tenant_id, object_id=identity.object_id, user=other)


def test_identity_user_unique(identity):
    with pytest.raises(IntegrityError), transaction.atomic():
        Identity.objects.create(tenant_id=uuid4(), object_id=uuid4(), user=identity.user)


def test_identity_user_protected(identity):
    with pytest.raises(ProtectedError):
        identity.user.delete()


@pytest.mark.parametrize("changes", [{"workspace": None}, {"role": 0}, {"revision": 0}, {"close_reason": ""}])
def test_invalid_invitation(invitation_data, changes):
    with pytest.raises(IntegrityError), transaction.atomic():
        Invitation.objects.create(**(invitation_data | changes))


def test_both_scopes_invalid(invitation_data, project):
    with pytest.raises(IntegrityError), transaction.atomic():
        Invitation.objects.create(project=project, **invitation_data)


def test_expiry_must_follow_creation(invitation_data):
    invitation_data["expires_at"] = invitation_data["created_at"]
    with pytest.raises(IntegrityError), transaction.atomic():
        Invitation.objects.create(**invitation_data)


def test_closed_invitation_requires_reason(invitation_data):
    with pytest.raises(IntegrityError), transaction.atomic():
        Invitation.objects.create(closed_at=timezone.now(), **invitation_data)


@pytest.mark.parametrize("scope", ["workspace", "project"])
def test_unique_open_invitation(scope, invitation_data, request):
    if scope == "project":
        invitation_data.update(workspace=None, project=request.getfixturevalue("project"))
    invitation = Invitation.objects.create(**invitation_data)
    with pytest.raises(IntegrityError), transaction.atomic():
        Invitation.objects.create(**invitation_data)
    invitation.closed_at = timezone.now()
    invitation.close_reason = Invitation.CloseReason.REVOKED
    invitation.save(update_fields=["closed_at", "close_reason"])
    assert Invitation.objects.create(**invitation_data).pk != invitation.pk


def test_invitation_protects_both_identities(invitation_data):
    invitation = Invitation.objects.create(**invitation_data)
    for identity in (invitation.inviter, invitation.invitee):
        with pytest.raises(ProtectedError):
            identity.delete()


@pytest.mark.parametrize("scope", ["workspace", "project"])
def test_hard_deleting_scope_cascades(scope, invitation_data, request):
    if scope == "project":
        invitation_data.update(workspace=None, project=request.getfixturevalue("project"))
    invitation = Invitation.objects.create(**invitation_data)
    invitation_data[scope].delete(soft=False)
    assert not Invitation.objects.filter(pk=invitation.pk).exists()


@pytest.mark.parametrize("field", ["tenant_id", "object_id", "user_id"])
def test_identity_binding_immutable(identity, other, field):
    value = other.pk if field == "user_id" else uuid4()
    with pytest.raises(IntegrityError), transaction.atomic():
        Identity.objects.filter(pk=identity.pk).update(**{field: value})


def test_identity_version_positive(identity):
    with pytest.raises(IntegrityError), transaction.atomic():
        Identity.objects.filter(pk=identity.pk).update(session_version=0)


def test_lock_rows_requires_transaction():
    with pytest.raises(TransactionManagementError):
        lock_rows(LockKeys())


def test_lock_rows_reads_current_state_and_locks_workspace_without_member(identity, workspace, project):
    keys = LockKeys(
        identity_ids={identity.pk},
        user_ids={identity.user_id},
        workspace_ids={workspace.pk},
        project_ids={project.pk},
        workspace_member_ids={uuid4()},
        project_member_ids={uuid4()},
        workspace_invitation_ids={uuid4()},
        project_invitation_ids={uuid4()},
    )
    Identity.objects.filter(pk=identity.pk).update(session_version=2)
    with transaction.atomic(), CaptureQueriesContext(connection) as queries:
        rows = lock_rows(keys)

    locked_tables = [query["sql"].split(' FROM "')[1].split('"')[0] for query in queries]
    assert locked_tables == [
        "company_sso_identities",
        "users",
        "workspaces",
        "projects",
        "workspace_members",
        "project_members",
        "company_sso_invitations",
        "company_sso_invitations",
    ]
    assert '"workspace_id" IS NOT NULL' in queries[-2]["sql"]
    assert '"project_id" IS NOT NULL' in queries[-1]["sql"]
    assert all("ASC FOR UPDATE" in query["sql"] for query in queries)
    assert rows.identities[identity.pk].session_version == 2
    assert rows.workspaces[workspace.pk] == workspace
    assert rows.workspace_members == {}
