# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from collections import Counter

from django.db import transaction
from django.db.models import Min, Q
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.gzip import gzip_page
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission, visible_issue_q
from plane.db.models import Issue, IssueActivity, WorkspaceMember
from plane.utils.grouper import issue_on_results, issue_queryset_grouper
from plane.utils.issue_filters import issue_filters
from plane.utils.issue_tree import lock_project, require_project_writer, type_event
from plane.utils.order_queryset import order_issue_queryset
from plane.utils.work_item_types import active_types
from .base import IssueViewSet


class Batch(serializers.Serializer):
    ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False, max_length=100)


class TypeBatch(serializers.Serializer):
    ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False, max_length=5000)
    type_id = serializers.UUIDField()


class IssueTreeViewSet(IssueViewSet):
    def scoped(self):
        if not WorkspaceMember.objects.filter(
            workspace__slug=self.kwargs["slug"], workspace__deleted_at=None, member=self.request.user, is_active=True
        ).exists():
            raise PermissionDenied()
        return self.get_queryset().filter(visible_issue_q(self.request.user))

    def projection(self, ordered):
        params = self.request.query_params.copy()
        params.pop("sub_issue", None)
        qs = self.filter_queryset(self.scoped()).filter(**issue_filters(params, "GET"))
        if params.get("search"):
            qs = qs.filter(name__icontains=params["search"])
        order = params.get("order_by", "-created_at")
        if ordered and order not in ("sub_issues_count", "-sub_issues_count"):
            field = order.removeprefix("-")
            direction = "-" if order.startswith("-") else ""
            if field in ("link_count", "attachment_count"):
                qs = self.apply_annotations(qs).annotate(sort_count=Coalesce(field, 0))
                key = direction + "sort_count"
            elif field == "estimate_point__key":
                key = order
            elif field == "issue_cycle__cycle__name":
                qs = qs.annotate(
                    cycle_name=Min(
                        "issue_cycle__cycle__name",
                        filter=Q(issue_cycle__deleted_at=None, issue_cycle__cycle__deleted_at=None),
                    )
                )
                key = direction + "cycle_name"
            else:
                qs, key = order_issue_queryset(qs, order)
                if order in ("state__group", "-state__group"):
                    key = "state_order"
            qs = qs.order_by(key, "id")
        else:
            qs = qs.order_by("id")
        parents = dict(qs.values_list("id", "parent_id"))
        counts = Counter(parents.values())
        return qs, parents, counts

    @method_decorator(gzip_page)
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def tree(self, request, slug, project_id):
        _, parents, counts = self.projection(True)
        ids = list(parents)
        order = request.query_params.get("order_by")
        if order in ("sub_issues_count", "-sub_issues_count"):
            ids.sort(key=lambda i: counts[i], reverse=order.startswith("-"))
        return Response(
            {"nodes": [{"id": pk, "visible_parent_id": parents[pk] if parents[pk] in parents else None} for pk in ids]}
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def rows(self, request, slug, project_id):
        batch = Batch(data=request.data)
        batch.is_valid(raise_exception=True)
        qs, parents, counts = self.projection(False)
        ids = set(batch.validated_data["ids"]).intersection(parents)
        qs = self.apply_annotations(qs.filter(pk__in=ids))
        items = issue_on_results(issue_queryset_grouper(qs, None, None), None, None)
        for item in items:
            parent = item.pop("parent_id")
            item.pop("sub_issues_count", None)
            item["visible_parent_id"] = parent if parent in parents else None
            item["visible_children_count"] = counts[item["id"]]
        return Response({"items": items})

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    @transaction.atomic
    def set_type(self, request, slug, project_id):
        batch = TypeBatch(data=request.data)
        batch.is_valid(raise_exception=True)
        ids = set(batch.validated_data["ids"])
        lock_project(project_id)
        require_project_writer(project_id, request.user)
        allowed = self.scoped().filter(id__in=ids).values("id")
        issues = list(
            Issue.objects.filter(pk__in=allowed).select_related("type").order_by("pk").select_for_update(of=("self",))
        )
        if len(issues) != len(ids):
            raise PermissionDenied()
        kind = active_types(issues[0].workspace_id).filter(pk=batch.validated_data["type_id"]).first()
        if not kind:
            raise serializers.ValidationError({"type_id": "invalid_type"})
        changes = [type_event(issue, issue.type, kind, request.user.pk) for issue in issues if issue.type_id != kind.pk]
        if changes:
            Issue.objects.filter(pk__in=[event.issue_id for event in changes]).update(
                type=kind, updated_at=timezone.now(), updated_by=request.user
            )
            IssueActivity.objects.bulk_create(changes, batch_size=500)
        return Response({"updated": len(changes)})
