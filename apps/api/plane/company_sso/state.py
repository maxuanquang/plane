# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import re
from uuid import UUID

from django.conf import settings
from django.db import DEFAULT_DB_ALIAS

from plane.db.models import Profile, Workspace

from .errors import SSOError
from .invitations import InvitationService
from .lifecycle import require_member
from .models import Identity
from .scopes import Scope

_LOGIN_SLUGS = {"login", "logout"}
_RESERVED = {
    "api",
    "auth",
    "god-mode",
    "admin",
    "sign-in",
    "sign-up",
    "sign-out",
    "onboarding",
    "create-workspace",
    "invitations",
    "instances",
    "settings",
    "spaces",
}
_PATH = re.compile(r"/([a-zA-Z0-9_-]{1,48})(?:/projects(?:/([0-9a-f-]{36})(?:/(issues|overview))?)?)?/?")


class AccessState:
    @staticmethod
    def read(actor: Identity, next_path: str) -> dict[str, str]:
        workspaces = (
            Workspace.objects.using(DEFAULT_DB_ALIAS)
            .filter(
                workspace_member__member_id=actor.user_id,
                workspace_member__is_active=True,
                workspace_member__deleted_at__isnull=True,
            )
            .order_by("created_at", "id")
        )
        fallback = workspaces.first()
        if not fallback:
            invited = InvitationService(settings.SSO_CONFIG).visible(actor, None).exists()
            return {"state": "invited" if invited else "waiting", "redirect_to": "/invitations"}
        if next_path in ("/invitations", "/invitations/"):
            return {"state": "active", "redirect_to": "/invitations"}
        match = _PATH.fullmatch(next_path)
        if (
            match
            and match[1].lower() not in _RESERVED
            and not (match[1].lower() in _LOGIN_SLUGS and next_path.rstrip("/") == f"/{match[1]}")
        ):
            try:
                scope = Scope.resolve(match[1], UUID(match[2]) if match[2] else None)
                require_member(actor, scope)
            except (SSOError, ValueError):
                raise SSOError("ACCESS_DENIED", 403) from None
            return {"state": "active", "redirect_to": next_path.rstrip("/")}
        last = (
            Profile.objects.using(DEFAULT_DB_ALIAS)
            .filter(user_id=actor.user_id)
            .values_list("last_workspace_id", flat=True)
            .first()
        )
        workspace = (workspaces.filter(pk=last).first() if last else None) or fallback
        path = f"/{workspace.slug}"
        if not _PATH.fullmatch(path) or workspace.slug.lower() in _RESERVED or "/" in workspace.slug:
            raise SSOError("ACCESS_DENIED", 403)
        if workspace.slug.lower() in _LOGIN_SLUGS:
            path += "/projects"
        return {"state": "active", "redirect_to": path}
