# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import datetime, timedelta
from functools import partial
from uuid import UUID, uuid4

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import DEFAULT_DB_ALIAS, transaction
from django.db.models import Exists, OuterRef, Q, QuerySet
from django.db.models.functions import Lower, Trim
from django.utils import timezone

from .audit import audit_event
from .config import SSOConfig
from .errors import SSOError
from .locks import LockKeys, lock_rows
from .mail import legacy_mail_enabled
from .memberships import accept_membership, grant_project_membership, invalidate_membership_on_commit
from .models import CloseReason, Identity, Invitation
from .scopes import Scope, project_members, project_role_allowed, workspace_members

ROLES = {5, 15, 20}
INVITATION_LIFETIME = timedelta(days=7)


def _invitations() -> QuerySet[Invitation]:
    return Invitation.objects.using(DEFAULT_DB_ALIAS)


def _role(value: int) -> None:
    if type(value) is not int or value not in ROLES:
        raise SSOError("INVALID_REQUEST", 400)


def _locked_scope(scope: Scope, identities: list[Identity], invitations: QuerySet[Invitation]) -> None:
    user_ids = {identity.user_id for identity in identities}
    workspace_ids = workspace_members(scope.workspace_id).filter(member_id__in=user_ids).values_list("pk", flat=True)
    project_ids = set()
    project_member_ids = set()
    if scope.project_id is not None:
        project_ids.add(scope.project_id)
        project_member_ids = set(
            project_members(scope.workspace_id, scope.project_id)
            .filter(member_id__in=user_ids)
            .values_list("pk", flat=True)
        )
    invitation_ids = set(invitations.values_list("pk", flat=True))
    lock_rows(
        LockKeys(
            identity_ids={identity.pk for identity in identities},
            user_ids=user_ids,
            workspace_ids={scope.workspace_id},
            project_ids=project_ids,
            workspace_member_ids=set(workspace_ids),
            project_member_ids=project_member_ids,
            workspace_invitation_ids=invitation_ids if scope.project_id is None else set(),
            project_invitation_ids=invitation_ids if scope.project_id is not None else set(),
        )
    )
    # Fresh primary reads below are serialized by the scope lock, including
    # members and invitations that did not yet exist during ID discovery.
    scope.check()


class InvitationService:
    def __init__(self, config: SSOConfig, *, request_id: UUID | None = None):
        self.config = config
        self.request_id = request_id or uuid4()

    def _eligible(self) -> QuerySet[Identity]:
        return (
            Identity.objects.using(DEFAULT_DB_ALIAS)
            .annotate(normalized_email=Lower(Trim("user__email")))
            .filter(
                tenant_id=self.config.entra_tenant_id,
                disabled_at__isnull=True,
                user__is_active=True,
                user__is_bot=False,
                user__masked_at__isnull=True,
                normalized_email__endswith=f"@{self.config.company_email_domain}",
            )
        )

    def _require_actor(self, actor: Identity) -> None:
        if (
            not self._eligible()
            .filter(pk=actor.pk, user_id=actor.user_id, session_version=actor.session_version)
            .exists()
        ):
            raise SSOError("ACCESS_DENIED", 403)

    def available(
        self, queryset: QuerySet[Invitation], now: datetime, *, exclude_members: bool = True
    ) -> QuerySet[Invitation]:
        """Apply current invitation eligibility, including project role limits.

        Acceptance can retain already-member rows to close them without writing a grant.
        Call inside the ordered write locks for mutation decisions.
        """
        eligible = self._eligible().values("pk")
        workspace = workspace_members(OuterRef("workspace_id")).filter(is_active=True)
        parent_workspace = workspace_members(OuterRef("project__workspace_id")).filter(is_active=True)
        project = project_members(OuterRef("project__workspace_id"), OuterRef("project_id")).filter(is_active=True)
        workspace_scope = Q(
            workspace__isnull=False,
            workspace__deleted_at__isnull=True,
        ) & Q(Exists(workspace.filter(member_id=OuterRef("inviter__user_id"), role=20)))
        project_scope = (
            Q(
                project__isnull=False,
                project__deleted_at__isnull=True,
                project__archived_at__isnull=True,
                project__workspace__deleted_at__isnull=True,
            )
            & Q(Exists(parent_workspace.filter(member_id=OuterRef("inviter__user_id"))))
            & Q(Exists(project.filter(member_id=OuterRef("inviter__user_id"), role=20)))
            & Q(
                Exists(
                    parent_workspace.filter(member_id=OuterRef("invitee__user_id")).filter(
                        Q(role=15) | Q(role=OuterRef("role"))
                    )
                )
            )
        )
        if exclude_members:
            workspace_scope &= ~Q(Exists(workspace.filter(member_id=OuterRef("invitee__user_id"))))
            project_scope &= ~Q(Exists(project.filter(member_id=OuterRef("invitee__user_id"))))

        return queryset.using(DEFAULT_DB_ALIAS).filter(
            workspace_scope | project_scope,
            inviter_id__in=eligible,
            invitee_id__in=eligible,
            closed_at__isnull=True,
            expires_at__gt=now,
        )

    def _batch(self, emails: list[dict]) -> dict[str, int]:
        if not isinstance(emails, list) or not emails:
            raise SSOError("INVALID_REQUEST", 400)
        batch = {}
        for entry in emails:
            if not isinstance(entry, dict) or not isinstance(entry.get("email"), str):
                raise SSOError("INVALID_REQUEST", 400)
            email = entry["email"].strip().lower()
            role = entry.get("role")
            _role(role)
            try:
                validate_email(email)
            except ValidationError as error:
                raise SSOError("INVALID_REQUEST", 400) from error
            if email.rsplit("@", 1)[-1] != self.config.company_email_domain or email in batch:
                raise SSOError("INVALID_REQUEST", 400)
            batch[email] = role
        return batch

    def _audit(self, actor: Identity, invitation: Invitation, action: str, reason: str) -> None:
        audit_event(
            action=action,
            reason=reason,
            result="applied",
            request_id=self.request_id,
            identity_id=invitation.invitee_id,
            operator_id=actor.user_id,
        )

    @transaction.atomic(using=DEFAULT_DB_ALIAS)
    def issue(self, actor: Identity, scope: Scope, emails: list[dict]) -> list[Invitation]:
        batch = self._batch(emails)
        discovered = list(self._eligible().filter(normalized_email__in=batch))
        invitee_ids = {identity.pk for identity in discovered}
        pending = _invitations().filter(**scope.invitation_keys(), invitee_id__in=invitee_ids, closed_at__isnull=True)
        _locked_scope(scope, [actor, *discovered], pending)
        self._require_actor(actor)
        scope.require_admin(actor.user_id)
        now = timezone.now()
        invitees = {
            identity.normalized_email: identity
            for identity in self._eligible().filter(pk__in=invitee_ids, normalized_email__in=batch)
        }
        if invitees.keys() != batch.keys() or len(invitees) != len(invitee_ids):
            raise SSOError("LINK_REQUIRED", 409)
        user_ids = {identity.pk: identity.user_id for identity in discovered}
        workspace_roles = dict(
            workspace_members(scope.workspace_id)
            .filter(member_id__in=user_ids.values(), is_active=True)
            .values_list("member_id", "role")
        )
        if scope.project_id is None:
            existing = workspace_roles.keys()
        else:
            existing = set(
                project_members(scope.workspace_id, scope.project_id)
                .filter(member_id__in=user_ids.values(), is_active=True)
                .values_list("member_id", flat=True)
            )
            for email, invitee in invitees.items():
                workspace_role = workspace_roles.get(invitee.user_id)
                if workspace_role is None or not project_role_allowed(workspace_role, batch[email]):
                    raise SSOError("INVITE_UNAVAILABLE", 409)
        if existing or pending.filter(expires_at__gt=now).exists():
            raise SSOError("INVITE_UNAVAILABLE", 409)

        for expired in pending:
            self._close(actor, expired, now, CloseReason.EXPIRED)
        invitations = [
            Invitation(
                **scope.invitation_keys(),
                inviter_id=actor.pk,
                invitee_id=invitees[email].pk,
                role=role,
                created_at=now,
                expires_at=now + INVITATION_LIFETIME,
            )
            for email, role in batch.items()
        ]
        _invitations().bulk_create(invitations)
        for invitation in invitations:
            self._audit(actor, invitation, "invitation_issue", "created")
        if not legacy_mail_enabled():
            from .tasks import enqueue_invitation

            versions = {identity.pk: identity.session_version for identity in invitees.values()}
            for invitation in invitations:
                transaction.on_commit(
                    partial(enqueue_invitation, str(invitation.pk), versions[invitation.invitee_id]),
                    using=DEFAULT_DB_ALIAS,
                )
        return invitations

    def visible(self, actor: Identity, scope: Scope | None) -> QuerySet[Invitation]:
        self._require_actor(actor)
        invitations = _invitations()
        if scope is None:
            invitations = invitations.filter(invitee_id=actor.pk)
        else:
            scope.check()
            scope.require_admin(actor.user_id)
            invitations = invitations.filter(
                Exists(
                    self._eligible().filter(pk=actor.pk, user_id=actor.user_id, session_version=actor.session_version)
                ),
                Exists(scope.admin_scope(actor.user_id)),
                **scope.invitation_keys(),
            )
        return self.available(invitations, timezone.now()).order_by("created_at", "pk")

    def _managed(self, actor: Identity, id: UUID, scope: Scope | None) -> Invitation:
        invitations = _invitations().filter(pk=id)
        snapshot = invitations.select_related("inviter", "invitee", "workspace", "project__workspace").first()
        if snapshot is None:
            raise SSOError("NOT_FOUND", 404)
        workspace = snapshot.workspace if snapshot.project_id is None else snapshot.project.workspace
        actual = Scope(workspace.pk, workspace.slug, snapshot.project_id)
        if scope is not None and scope != actual:
            raise SSOError("NOT_FOUND", 404)
        _locked_scope(actual, [actor, snapshot.inviter, snapshot.invitee], invitations)
        self._require_actor(actor)
        actual.require_admin(actor.user_id)
        invitation = invitations.filter(**actual.invitation_keys()).first()
        if invitation is None:
            raise SSOError("NOT_FOUND", 404)
        return invitation

    @transaction.atomic(using=DEFAULT_DB_ALIAS)
    def revise(self, actor: Identity, id: UUID, revision: int, role: int, *, scope: Scope | None = None) -> Invitation:
        _role(role)
        if type(revision) is not int or revision < 1:
            raise SSOError("INVALID_REQUEST", 400)
        invitation = self._managed(actor, id, scope)
        if invitation.project_id is not None:
            raise SSOError("INVALID_REQUEST", 400)
        if not self.available(_invitations().filter(pk=id), timezone.now()).exists():
            raise SSOError("INVITE_UNAVAILABLE", 409)
        if invitation.revision != revision:
            raise SSOError("INVITE_CHANGED", 409)
        invitation.role = role
        invitation.revision += 1
        invitation.save(using=DEFAULT_DB_ALIAS, update_fields=["role", "revision"])
        self._audit(actor, invitation, "invitation_revise", "role_changed")
        return invitation

    def _close(self, actor: Identity, invitation: Invitation, now: datetime, reason: CloseReason) -> None:
        invitation.closed_at = now
        invitation.close_reason = reason
        invitation.save(using=DEFAULT_DB_ALIAS, update_fields=["closed_at", "close_reason"])
        self._audit(actor, invitation, "invitation_close", reason)

    @transaction.atomic(using=DEFAULT_DB_ALIAS)
    def revoke(self, actor: Identity, id: UUID, *, scope: Scope | None = None) -> None:
        invitation = self._managed(actor, id, scope)
        if invitation.closed_at is None:
            now = timezone.now()
            if invitation.expires_at <= now:
                self._close(actor, invitation, now, CloseReason.EXPIRED)
            else:
                self._close(actor, invitation, now, CloseReason.REVOKED)

    @transaction.atomic(using=DEFAULT_DB_ALIAS)
    def accept(self, actor: Identity, id: UUID, revision: int) -> None:
        if type(revision) is not int or revision < 1:
            raise SSOError("INVALID_REQUEST", 400)

        invitations = _invitations().filter(pk=id, invitee_id=actor.pk)
        snapshot = invitations.select_related("inviter", "workspace", "project__workspace").first()
        if snapshot is None:
            raise SSOError("INVITE_UNAVAILABLE", 409)
        workspace = snapshot.workspace if snapshot.project_id is None else snapshot.project.workspace
        scope = Scope(workspace.pk, workspace.slug, snapshot.project_id)
        try:
            _locked_scope(scope, [actor, snapshot.inviter], invitations)
        except SSOError as error:
            if error.code != "NOT_FOUND":
                raise
            raise SSOError("INVITE_UNAVAILABLE", 409) from error

        self._require_actor(actor)
        now = timezone.now()
        invitation = self.available(
            invitations.filter(**scope.invitation_keys(), invitee__user_id=actor.user_id),
            now,
            exclude_members=False,
        ).first()
        if invitation is None:
            raise SSOError("INVITE_UNAVAILABLE", 409)
        if invitation.revision != revision:
            raise SSOError("INVITE_CHANGED", 409)

        reason = accept_membership(scope, actor.user_id, invitation)
        self._close(actor, invitation, now, reason)
        invalidate_membership_on_commit(scope)

    @transaction.atomic(using=DEFAULT_DB_ALIAS)
    def grant_project(self, actor: Identity, member: Identity, scope: Scope, role: int) -> None:
        _role(role)
        if scope.project_id is None:
            raise SSOError("INVALID_REQUEST", 400)
        pending = _invitations().filter(project_id=scope.project_id, invitee_id=member.pk, closed_at__isnull=True)
        _locked_scope(scope, [actor, member], pending)
        self._require_actor(actor)
        if not self._eligible().filter(pk=member.pk, user_id=member.user_id).exists():
            raise SSOError("INVITE_UNAVAILABLE", 409)

        workspace_roles = dict(
            workspace_members(scope.workspace_id)
            .filter(member_id__in=[actor.user_id, member.user_id], is_active=True)
            .values_list("member_id", "role")
        )
        memberships = {
            row.member_id: row
            for row in project_members(scope.workspace_id, scope.project_id).filter(
                member_id__in=[actor.user_id, member.user_id]
            )
        }
        requester = memberships.get(actor.user_id)
        workspace_admin = workspace_roles.get(actor.user_id) == 20
        if (
            actor.user_id not in workspace_roles
            or requester is None
            or not requester.is_active
            or (requester.role != 20 and not workspace_admin)
        ):
            raise SSOError("ACCESS_DENIED", 403)

        workspace_role = workspace_roles.get(member.user_id)
        if workspace_role is None or not project_role_allowed(workspace_role, role):
            raise SSOError("INVITE_UNAVAILABLE", 409)
        existing = memberships.get(member.user_id)
        if (
            not workspace_admin
            and existing is not None
            and existing.is_active
            and existing.role != role
            and existing.role >= requester.role
        ):
            raise SSOError("ACCESS_DENIED", 403)

        grant_project_membership(scope, member.user_id, role, existing)
        audit_event(
            action="project_member_grant",
            reason="direct_grant",
            result="applied",
            request_id=self.request_id,
            identity_id=member.pk,
            operator_id=actor.user_id,
        )
        now = timezone.now()
        for invitation in pending:
            reason = CloseReason.EXPIRED if invitation.expires_at <= now else CloseReason.ALREADY_MEMBER
            self._close(actor, invitation, now, reason)
        invalidate_membership_on_commit(scope)
