# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from functools import wraps

from crum import get_current_user
from django.db import connection, transaction
from django.utils import timezone
from rest_framework import serializers

from plane.db.models import Issue, IssueActivity, Project, Workspace
from plane.utils.uuid import convert_uuid_to_integer
from plane.utils.work_item_types import active_types, default_type


def lock_project(project_id):
    # Same transaction-scoped key as Issue.save() uses for allocation of sequence IDs.
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [convert_uuid_to_integer(project_id)])


def require_project_writer(project_id, actor, *, project_scoped=False):
    from plane.app.permissions import ROLE
    from plane.db.models import ProjectMember, WorkspaceMember
    from rest_framework.exceptions import PermissionDenied

    if not actor or not actor.is_authenticated:
        raise PermissionDenied()
    membership = ProjectMember.objects.filter(project_id=project_id, member=actor, is_active=True).first()
    if not membership:
        raise PermissionDenied()
    if project_scoped and membership.role in (ROLE.ADMIN.value, ROLE.MEMBER.value):
        return
    workspace = WorkspaceMember.objects.filter(
        workspace_id=membership.workspace_id, member=actor, is_active=True
    ).first()
    if not workspace or (
        membership.role not in (ROLE.ADMIN.value, ROLE.MEMBER.value) and workspace.role != ROLE.ADMIN.value
    ):
        raise PermissionDenied()


def validate_parent(project_id, issue_ids, parent_id):
    if not parent_id:
        return
    if not Issue.issue_objects.filter(pk=parent_id, project_id=project_id).exists():
        raise serializers.ValidationError({"parent_id": "invalid_parent"})
    visited = set(issue_ids)
    parents = dict(Issue.objects.filter(project_id=project_id).values_list("id", "parent_id"))
    while parent_id:
        if parent_id in visited or parent_id not in parents:
            raise serializers.ValidationError({"parent_id": "invalid_hierarchy"})
        visited.add(parent_id)
        parent_id = parents[parent_id]


def validate_choice(serializer, attrs):
    raw = serializer.initial_data
    if "type" in raw and "type_id" in raw and str(raw["type"]) != str(raw["type_id"]):
        raise serializers.ValidationError({"type_id": "ambiguous_type"})
    if "type" in raw and "type_id" not in raw:
        attrs["type"] = serializer.fields["type_id"].run_validation(raw["type"])
    if attrs.get("type"):
        workspace_id = getattr(serializer.instance, "workspace_id", None) or serializer.context.get("workspace_id")
        if not workspace_id:
            workspace_id = Project.objects.values_list("workspace_id", flat=True).get(
                pk=serializer.context["project_id"]
            )
        if not active_types(workspace_id).filter(pk=attrs["type"].id).exists():
            raise serializers.ValidationError({"type_id": "invalid_type"})
    if attrs.get("parent"):
        from plane.app.permissions import issue_hidden_from_guest_user

        actor = get_current_user()
        parent = attrs["parent"]
        if actor and actor.is_authenticated and issue_hidden_from_guest_user(actor.id, parent.project_id, parent.id):
            raise serializers.ValidationError({"parent_id": "invalid_parent"})


def type_event(issue, before, after, actor):
    return IssueActivity(
        issue_id=issue.id,
        project_id=issue.project_id,
        workspace_id=issue.workspace_id,
        actor_id=actor,
        created_by_id=actor,
        updated_by_id=actor,
        field="type",
        verb="updated",
        old_identifier=before.pk if before else None,
        new_identifier=after.pk,
        old_value=before.name if before else "",
        new_value=after.name,
        epoch=timezone.now().timestamp(),
    )


def safe_create(create):
    @wraps(create)
    @transaction.atomic
    def wrapped(serializer, validated_data):
        project_id = serializer.context["project_id"]
        lock_project(project_id)
        parent = validated_data.get("parent")
        if parent:
            validate_parent(project_id, [], parent.pk)
        if not validated_data.get("type") and not validated_data.get("is_draft"):
            workspace_id = serializer.context["workspace_id"]
            # Serialize default selection with save_type until the insert commits.
            Workspace.objects.select_for_update(no_key=True).only("id").get(pk=workspace_id)
            validated_data["type"] = default_type(workspace_id)
        actor = get_current_user()
        if actor and not serializer.context.get("allow_triage_state"):
            require_project_writer(
                project_id, actor, project_scoped=getattr(serializer, "project_scoped_create", False)
            )
        return create(serializer, validated_data)

    return wrapped


def safe_update(update):
    @wraps(update)
    @transaction.atomic
    def wrapped(serializer, instance, validated_data):
        lock_project(instance.project_id)
        # A stale serializer instance can otherwise overwrite a concurrent edit of another field.
        instance = Issue.objects.select_for_update().get(id=instance.id, project_id=instance.project_id)
        actor = get_current_user()
        if actor and ("parent" in validated_data or "type" in validated_data):
            require_project_writer(instance.project_id, actor)
        if validated_data.get("parent"):
            validate_parent(instance.project_id, [instance.pk], validated_data["parent"].pk)
        event = None
        if "type" in validated_data:
            kind = validated_data["type"]
            if not kind and instance.type_id:
                raise serializers.ValidationError({"type_id": "type_required"})
            if kind and kind.id != instance.type_id:
                user = get_current_user()
                event = type_event(instance, instance.type, kind, getattr(user, "id", None))
        updated = update(serializer, instance, validated_data)
        if event:
            IssueActivity.objects.bulk_create([event])
        return updated

    return wrapped
