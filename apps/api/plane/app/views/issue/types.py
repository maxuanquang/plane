# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import unicodedata

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.app.views.base import BaseAPIView
from plane.db.models import IssueType, Workspace, WorkspaceMember
from plane.utils.work_item_types import active_types


class Logo(serializers.Serializer):
    icon = serializers.ChoiceField(choices="target clipboard check flag idea alert tag shield calendar".split())
    color = serializers.ChoiceField(choices="purple blue green orange red teal gray pink".split())


class TypeInput(serializers.Serializer):
    name = serializers.CharField()
    description = serializers.CharField(max_length=100, required=False, allow_blank=True)
    logo_props = Logo()
    is_default = serializers.BooleanField(required=False)
    updated_at = serializers.DateTimeField(required=False)

    def validate_name(self, name):
        value = unicodedata.normalize("NFC", name.strip())
        if not 1 <= len(value) <= 40:
            raise serializers.ValidationError("invalid_name")
        return value

    def validate_logo_props(self, props):
        if set(props) != {"icon", "color"}:
            raise serializers.ValidationError("invalid_icon")
        return props


def save_type(request, slug, pk=None):
    payload = TypeInput(data=request.data, partial=pk is not None)
    payload.is_valid(raise_exception=True)
    values = dict(payload.validated_data)
    version = values.pop("updated_at", None)
    try:
        with transaction.atomic():
            workspace = get_object_or_404(Workspace.objects.select_for_update(), slug=slug)
            types = active_types(workspace.id)
            item = get_object_or_404(types, pk=pk) if pk else IssueType(workspace=workspace)
            if pk and version != item.updated_at:
                return Response({"code": "stale_type"}, status=409)
            if item.is_default and values.get("is_default") is False:
                return Response({"code": "default_required"}, status=400)
            if values.get("is_default"):
                types.filter(is_default=True).exclude(pk=item.pk).update(
                    is_default=False, updated_at=timezone.now(), updated_by=request.user
                )
            for field, value in values.items():
                if field == "logo_props":
                    value = {**item.logo_props, **value}
                setattr(item, field, value)
            item.save()
            data = types.values("id", "name", "description", "logo_props", "is_default", "updated_at").get(pk=item.pk)
            return Response(data, status=200 if pk else 201)
    except IntegrityError as exc:
        if getattr(getattr(exc.__cause__, "diag", None), "constraint_name", None) != "uq_ws_active_type_name":
            raise
        return Response({"code": "duplicate_name", "field": "name"}, status=409)


class WorkItemTypesEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug):
        member = get_object_or_404(
            WorkspaceMember.objects.select_related("workspace"),
            workspace__slug=slug,
            member=request.user,
            is_active=True,
            workspace__deleted_at__isnull=True,
        )
        fields = ["id", "name", "logo_props", "is_default"]
        if member.role == ROLE.ADMIN.value:
            fields.extend(["description", "updated_at"])
        return Response({"items": list(active_types(member.workspace_id).order_by("created_at", "id").values(*fields))})

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        return save_type(request, slug)


class WorkItemTypeEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, pk):
        return save_type(request, slug, pk)
