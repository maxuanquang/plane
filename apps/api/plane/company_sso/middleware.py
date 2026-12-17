# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import re
from urllib.parse import urlsplit

from django.conf import settings
from django.http import HttpResponse

from .gateway import parse_claims
from .sessions import has_workspace, valid_session

SESSION = "/api/company-sso/v1/session/"
ADMIN = "/api/instances/"
ADMIN_LOGIN = ADMIN + "admins/sign-in/"
CSRF = "/auth/get-csrf-token/"
LOGOUT = "/auth/sign-out/"
WAITING_READ = {
    "/api/users/session/",
    "/api/users/me/",
    "/api/users/me/profile/",
    "/api/users/me/settings/",
    "/api/users/me/workspaces/",
    "/api/users/me/instance-admin/",
    "/api/workspaces/",
}


def waiting_access(path, method):
    if method in ("GET", "HEAD") and path in WAITING_READ:
        return True
    return method in ("GET", "POST") and (
        path in (LOGOUT, "/api/users/me/workspaces/invitations/")
        or re.fullmatch(r"/api/workspaces/[^/]+/invitations/[0-9a-fA-F-]+/join/", path)
    )


class GatewayMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.SSO_MODE != "required" and request.path_info == SESSION:
            return HttpResponse(status=404)
        if settings.SSO_MODE != "required" or (request.path == "/" and request.method == "GET"):
            return self.get_response(request)
        status = self.reject(request)
        response = HttpResponse(status=status) if status else self.get_response(request)
        response["Cache-Control"] = "private, no-store"
        return response

    def reject(self, request):
        path = request.path_info
        admin = path.startswith(ADMIN)
        read = request.method in ("GET", "HEAD")
        if (
            path.startswith(("/api/v1/", "/api/public/", "/api/users/me/email/"))
            or (path.startswith("/auth/") and path not in (CSRF, LOGOUT))
            or (path == "/api/workspaces/" and not read)
            or (path == "/api/users/me/" and request.method == "DELETE")
            or path.startswith(ADMIN + "admins/sign-up")
            or "X-Api-Key" in request.headers
        ):
            return 403

        # Only the isolated API listener is reachable by CE Live/PDF. Ingress
        # always preserves the public host and overwrites all gateway headers.
        host = request.get_host().lower()
        internal = host in ("api", "api:8000")
        if internal:
            if (
                admin
                or path.startswith(("/auth/", "/api/company-sso/"))
                or any(name.lower().startswith("x-gateway-") for name in request.headers)
            ):
                return 403
        else:
            if host != urlsplit(settings.WEB_URL).netloc.lower():
                return 403
            try:
                request.gateway_claims = parse_claims(
                    request.headers, settings.ENTRA_TENANT_ID, settings.COMPANY_EMAIL_DOMAIN
                )
            except ValueError:
                return 403
            if not read and path in (SESSION, LOGOUT, ADMIN_LOGIN, ADMIN + "admins/sign-out/"):
                if request.headers.get("Origin") != settings.WEB_URL.rstrip("/"):
                    return 403
            if read and path in (CSRF, ADMIN):
                return None
            if path == ADMIN_LOGIN and request.method == "POST":
                return None
            if not request.user.is_authenticated and (path == SESSION or (read and path == ADMIN + "admins/session/")):
                return None

        if not valid_session(request, admin, internal):
            request.session.flush()
            return 401
        if not admin and path != SESSION and not waiting_access(path, request.method):
            if not has_workspace(request.user.id):
                return 403
        return None
