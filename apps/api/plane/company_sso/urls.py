# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path

from .assets import UploadView
from .views import AcceptView, DetailView, ManageView, MineView, SessionView

app_name = "company_sso"

urlpatterns = [
    path("assets/<uuid:asset_id>/", UploadView.as_view()),
    path("session/", SessionView.as_view()),
    path("invitations/", MineView.as_view()),
    path("invitations/<uuid:id>/accept/", AcceptView.as_view()),
]
for prefix in ("workspaces/<str:slug>/", "workspaces/<str:slug>/projects/<uuid:project_id>/"):
    urlpatterns.extend(
        [
            path(prefix + "invitations/", ManageView.as_view()),
            path(prefix + "invitations/<uuid:id>/", DetailView.as_view()),
        ]
    )
