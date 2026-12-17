# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE
from plane.app.views.base import BaseAPIView
from plane.company_sso.errors import SSOError
from plane.company_sso.guard import failure
from plane.company_sso.lifecycle import required
from plane.company_sso.sessions import EXPIRES_AT
from plane.db.models.session import Session
from plane.db.models import Page, Project, ProjectPage


class PageLiveAccessEndpoint(BaseAPIView):
    """Tell the live server whether the session user may open a page's collaboration socket.

    Hocuspocus loads a document once and hands it to every later connection without fetching
    it again, so the live server asks here on every connection with the user's own cookie.
    The rules mirror ProjectPagePermission: an active project member, only the owner for a
    private page, and guests only reach their own pages unless the project enables
    guest_view_all_features. A denial is always a 404 so it never confirms the page exists.

    Required SSO additionally binds each grant to a user and absolute expiry. In CE,
    `?action=view` answers {project_id, read_only}; `?action=edit` answers {project_id} only for a
    user who may change the page. Lock and archive are left to the editor: a read-only flag
    would outlast an unlock. It reads the primary (BaseAPIView.use_read_replica is False), so a
    revoked membership is never granted from a lagging replica.
    """

    def post(self, request, slug, page_id):
        # Live forwards the PDF caller's POST token for normal Django CSRF validation.
        if not required():
            return self.http_method_not_allowed(request)
        return self.get(request, slug, page_id)

    def get(self, request, slug, page_id):
        action = request.query_params.get("action")
        if action not in ("view", "edit"):
            if required():
                return failure(SSOError("INVALID_REQUEST", 400), request)
            return Response({"error": "action must be view or edit"}, status=status.HTTP_400_BAD_REQUEST)

        def grant(project_id, read_only):
            data = {"project_id": str(project_id)}
            if required():
                expiry = (
                    Session.objects.using("default")
                    .filter(session_key=request.session.session_key)
                    .values_list("expire_date", flat=True)
                    .first()
                )
                if expiry is None:
                    return failure(SSOError("NO_SESSION", 401), request)
                data.update(
                    user_id=str(request.sso_identity.user_id),
                    read_only=read_only,
                    effective_until=int(
                        min(
                            request.session[EXPIRES_AT],
                            request.sso_principal.expires_at.timestamp(),
                            expiry.timestamp(),
                        )
                    ),
                )
            elif action == "view":
                data["read_only"] = read_only
            return Response(data)

        links = ProjectPage.objects.filter(
            page_id=page_id,
            workspace__slug=slug,
            deleted_at__isnull=True,
            page__deleted_at__isnull=True,
            project__deleted_at__isnull=True,
            project__project_projectmember__member=request.user,
            project__project_projectmember__is_active=True,
            project__project_projectmember__deleted_at__isnull=True,
        ).values_list("project_id", "project__project_projectmember__role", "page__owned_by_id", "page__access")

        if required():
            links = links.filter(project__workspace__slug=slug, page__workspace__slug=slug)
        read_only_link = None
        for project_id, role, owner_id, access in links:
            is_owner = owner_id == request.user.id
            if not is_owner:
                if access == Page.PRIVATE_ACCESS:
                    continue
                if (
                    role == ROLE.GUEST.value
                    and not Project.objects.filter(pk=project_id, guest_view_all_features=True).exists()
                ):
                    continue
            # Guests may view pages they do not own but, like PATCH on the page, never edit them.
            read_only = not is_owner and role == ROLE.GUEST.value
            if action == "edit":
                if read_only:
                    continue
                return grant(project_id, False)
            if read_only:
                # a page linked to several projects: keep looking for a link that allows editing
                read_only_link = read_only_link or project_id
                continue
            return grant(project_id, False)

        if read_only_link:
            return grant(read_only_link, True)
        if required():
            return failure(SSOError("NOT_FOUND", 404), request)
        return Response({"error": "Page not found"}, status=status.HTTP_404_NOT_FOUND)
