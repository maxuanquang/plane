# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from plane.db.models import IssueType

DEFAULT_TYPES = (
    ("Mục tiêu", "Kết quả cần đạt, có thể đo lường hoặc kiểm chứng.", "target", "purple"),
    ("Kế hoạch", "Nhóm các việc cần thực hiện để đạt một kết quả.", "clipboard", "blue"),
    ("Công việc", "Việc cụ thể có thể giao cho một người và đặt thời hạn.", "check", "green"),
)


def active_types(workspace_id):
    return IssueType.objects.filter(workspace_id=workspace_id, is_active=True, is_epic=False)


def default_type(workspace_id):
    return active_types(workspace_id).filter(is_default=True).first()


def ensure_types(workspace):
    # Called inside the new workspace transaction. Never seed from a read.
    if not active_types(workspace.pk).exists():
        for name, description, icon, color in DEFAULT_TYPES:
            IssueType.objects.create(
                workspace=workspace,
                name=name,
                description=description,
                logo_props={"icon": icon, "color": color},
                is_default=icon == "check",
            )
