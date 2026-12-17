# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from functools import wraps
from uuid import UUID, uuid4

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db import DEFAULT_DB_ALIAS, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.response import Response

from plane.db.models import Project, ProjectMember, WorkspaceMember

from .audit import audit_event
from .errors import SSOError
from .invitations import InvitationService
from .locks import LockKeys, lock_rows
from .memberships import invalidate_membership_on_commit
from .models import CloseReason, Identity, Invitation
from .scopes import Scope, project_members, workspace_members


def required():
    return settings.SSO_CONFIG.mode == "required"


def require_member(actor: Identity, scope: Scope, *, allow_archived=False) -> None:
    scope.check(allow_archived=allow_archived)
    InvitationService(settings.SSO_CONFIG)._require_actor(actor)
    if not workspace_members(scope.workspace_id).filter(member_id=actor.user_id, is_active=True).exists():
        raise SSOError("ACCESS_DENIED", 403)
    if (
        scope.project_id
        and not project_members(scope.workspace_id, scope.project_id)
        .filter(member_id=actor.user_id, is_active=True)
        .exists()
    ):
        raise SSOError("ACCESS_DENIED", 403)


def _pending(scope, affected):
    rows = Invitation.objects.using(DEFAULT_DB_ALIAS).filter(closed_at__isnull=True)
    if scope.project_id:
        rows = rows.filter(project_id=scope.project_id, project__workspace_id=scope.workspace_id)
    else:
        rows = rows.filter(Q(workspace_id=scope.workspace_id) | Q(project__workspace_id=scope.workspace_id))
    if affected:
        rows = rows.filter(Q(inviter__user_id__in=affected) | Q(invitee__user_id__in=affected))
    return rows


def close_invalid(scope: Scope, affected: set[UUID]) -> int:
    """Caller owns the workspace lock. Empty affected means the whole scope."""
    rows = _pending(scope, affected)
    lock_rows(
        LockKeys(
            workspace_invitation_ids=set(rows.filter(project_id=None).values_list("id", flat=True)),
            project_invitation_ids=set(rows.filter(workspace_id=None).values_list("id", flat=True)),
        )
    )
    now = timezone.now()
    service = InvitationService(settings.SSO_CONFIG)
    invalid = rows.exclude(pk__in=service.available(rows, now).values("pk"))
    if affected:
        # A prior redundant invitation must not become usable after removal.
        members = (
            project_members(scope.workspace_id, scope.project_id)
            if scope.project_id
            else workspace_members(scope.workspace_id)
        )
        removed = affected - set(
            members.filter(member_id__in=affected, is_active=True).values_list("member_id", flat=True)
        )
        invalid |= rows.filter(invitee__user_id__in=removed)
    count = 0
    for row in invalid:
        reason = CloseReason.EXPIRED if row.expires_at <= now else CloseReason.REVOKED
        row.closed_at = now
        row.close_reason = reason
        row.save(using=DEFAULT_DB_ALIAS, update_fields=["closed_at", "close_reason"])
        audit_event(
            action="invitation_close",
            reason=reason,
            result="applied",
            identity_id=row.invitee_id,
            request_id=service.request_id,
        )
        count += 1
    return count


def _uuid(value):
    try:
        return UUID(str(value))
    except ValueError:
        raise SSOError("INVALID_REQUEST", 400) from None


def grant_members(actor: Identity, scope, roles):
    # Lock the whole batch before the first individual grant. Otherwise two
    # overlapping batches could acquire another identity after the workspace.
    user_ids = {_uuid(key) for key in roles} | {actor.user_id}
    identities = _lock_people(user_ids, actor)
    service = InvitationService(settings.SSO_CONFIG)
    for key, role in roles.items():
        service.grant_project(actor, identities[_uuid(key)], scope, role)
    close_invalid(scope, user_ids)


def _lock_people(user_ids, actor):
    ids = Identity.objects.using(DEFAULT_DB_ALIAS).filter(user_id__in=user_ids).values_list("pk", flat=True)
    locked = lock_rows(LockKeys(identity_ids=set(ids), user_ids=user_ids))
    people = {identity.user_id: identity for identity in locked.identities.values()}
    # Authentication precedes the locks. A disable + re-enable can leave an
    # eligible identity whose old session may no longer authorize this write.
    current = people.get(actor.user_id)
    if (
        set(people) != user_ids
        or not current
        or current.pk != actor.pk
        or current.session_version != actor.session_version
    ):
        raise SSOError("ACCESS_DENIED", 403)
    return people


def require_personal_write(actor: Identity, *, lock=False):
    """Require at least one live workspace. Lock it for local DB mutations."""
    memberships = WorkspaceMember.objects.using(DEFAULT_DB_ALIAS).filter(
        member_id=actor.user_id, is_active=True, workspace__deleted_at=None
    )
    if lock:
        _lock_people({actor.user_id}, actor)
        memberships = memberships.select_for_update(of=("self",))
    InvitationService(settings.SSO_CONFIG)._require_actor(actor)
    if not memberships.exists():
        raise SSOError("ACCESS_DENIED", 403)


def _lock_scope(scope, user_ids, projects):
    lock_rows(LockKeys(workspace_ids={scope.workspace_id}))
    Scope(scope.workspace_id, scope.slug).check()
    members = workspace_members(scope.workspace_id).filter(member_id__in=user_ids)
    project_rows = ProjectMember.objects.using(DEFAULT_DB_ALIAS).filter(
        workspace_id=scope.workspace_id, member_id__in=user_ids
    )
    if projects:
        if Project.objects.using(DEFAULT_DB_ALIAS).filter(
            workspace_id=scope.workspace_id, pk__in=projects
        ).count() != len(projects):
            raise SSOError("NOT_FOUND", 404)
        project_rows = project_rows.filter(project_id__in=projects)
    else:
        projects = set(project_rows.values_list("project_id", flat=True))
        projects.update(
            Project.objects.using(DEFAULT_DB_ALIAS)
            .filter(workspace_id=scope.workspace_id, project_lead_id__in=user_ids)
            .values_list("pk", flat=True)
        )
    lock_rows(
        LockKeys(
            project_ids=projects,
            workspace_member_ids=set(members.values_list("pk", flat=True)),
            project_member_ids=set(project_rows.values_list("pk", flat=True)),
        )
    )


def _change(view, instance, request, args, kwargs, operation):
    assignment = operation in {"create_project", "edit_project"}
    project_pk = operation in {"edit_project", "delete_project"}
    joining = operation == "join"
    whole = operation in {"edit_project", "delete_project", "archive", "restore", "workspace"}
    parent = Scope.resolve(kwargs["slug"])
    project_id = kwargs.get("pk" if project_pk else "project_id")
    scope = Scope(parent.workspace_id, parent.slug, _uuid(project_id) if project_id else None)
    actor_id = request.user.pk
    people = {actor_id}
    if assignment:
        for key in ("project_lead", "default_assignee"):
            if request.data.get(key):
                people.add(_uuid(request.data[key]))
    if request.sso_identity.user_id != actor_id:
        raise SSOError("ACCESS_DENIED", 403)
    identities = _lock_people(people, request.sso_identity)
    affected = {actor_id}
    if operation == "member":
        members = (
            project_members(scope.workspace_id, scope.project_id)
            if scope.project_id
            else workspace_members(scope.workspace_id)
        )
        affected = {members.get(pk=kwargs["pk"], is_active=True).member_id}
    projects = {scope.project_id} if scope.project_id else set()
    if joining:
        values = request.data.get("project_ids")
        if not isinstance(values, list) or not values:
            raise SSOError("INVALID_REQUEST", 400)
        projects = {_uuid(value) for value in values}
    _lock_scope(scope, people | affected, projects)
    for identity in identities.values():
        require_member(identity, parent)
    if operation == "restore":
        require_member(identities[actor_id], scope, allow_archived=True)
    elif scope.project_id:
        scope.check()
    if joining:
        for pk in projects:
            Scope(parent.workspace_id, parent.slug, pk).check()
    # Run Plane's role checks inside the lock, including allow_permission.
    response = view(instance, request, *args, **kwargs)
    if response.status_code < 300:
        if joining:
            for pk in projects:
                joined = Scope(parent.workspace_id, parent.slug, pk)
                _pending(joined, affected).filter(invitee__user_id=actor_id).update(
                    closed_at=timezone.now(), close_reason=CloseReason.ALREADY_MEMBER
                )
                invalidate_membership_on_commit(joined)
        elif not assignment or scope.project_id:
            close_invalid(scope, set() if whole else affected)
            invalidate_membership_on_commit(scope)
    return response


def membership_write(operation):
    """Serialize CE writes with SSO acceptance while retaining Plane permissions."""

    def decorate(view):
        @wraps(view)
        def wrapped(instance, request, *args, **kwargs):
            if not required():
                return view(instance, request, *args, **kwargs)
            try:
                with transaction.atomic(using=DEFAULT_DB_ALIAS):
                    if operation == "grant":
                        return view(instance, request, *args, **kwargs)
                    return _change(view, instance, request, args, kwargs, operation)
            except ObjectDoesNotExist:
                return error_response(SSOError("NOT_FOUND", 404))
            except SSOError as error:
                return error_response(error)

        return wrapped

    return decorate


def error_response(error):
    return Response(
        {"code": error.code, "request_id": str(uuid4())},
        status=error.status,
        headers={"Cache-Control": "private, no-store"},
    )


def dispatch(task, **kwargs):
    if required():
        transaction.on_commit(lambda: task.delay(**kwargs))
    else:
        task.delay(**kwargs)
