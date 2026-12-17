# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from uuid import uuid4

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.middleware.csrf import CsrfViewMiddleware
from django.utils.deprecation import MiddlewareMixin
from rest_framework.response import Response

from .access import AccessVerifier
from .admin import require_admin
from .audit import audit_event
from .errors import SSOError
from .lifecycle import require_member, required
from .models import Identity
from .routes import RouteKind, route_kind
from .scopes import Scope
from .sessions import linked_identity, logout_identity, require_session


def failure(error, request=None):
    request_id = request.sso_request_id if request else uuid4()
    actor = getattr(request, "sso_identity", None)
    audit_event(
        action="access",
        reason=error.code,
        result="denied",
        request_id=request_id,
        identity_id=actor.pk if actor else None,
        user_id=actor.user_id if actor else None,
    )
    return JsonResponse({"code": error.code, "request_id": str(request_id)}, status=error.status)


class SessionGuard(MiddlewareMixin):
    def process_response(self, request, response):
        if required():
            # Cover CE asset validation, permission decorators and parser errors.
            # Guard errors already use JsonResponse and retain their original code.
            match = request.resolver_match
            if (
                isinstance(response, Response)
                and response.status_code >= 400
                and match
                and match.route.startswith(("api/assets/v2/", "api/workspaces/file-assets/", "api/users/file-assets/"))
            ):
                codes = {401: "NO_SESSION", 403: "ACCESS_DENIED", 404: "NOT_FOUND", 429: "RATE_LIMITED"}
                status = response.status_code
                code = codes.get(status, "INVALID_REQUEST" if status < 500 else "IDENTITY_UNAVAILABLE")
                retry = response.get("Retry-After")
                response = failure(SSOError(code, status), request)
                if retry:
                    response["Retry-After"] = retry
            response["Cache-Control"] = "private, no-store"
        return response

    def process_view(self, request, view_func, view_args, view_kwargs):
        if not required():
            if request.resolver_match.namespace == "company_sso":
                return HttpResponse(status=404)
            return None
        request.sso_request_id = uuid4()
        try:
            request.sso_identity = self.require(request, route_kind(request.resolver_match, request.method))
        except SSOError as error:
            return failure(error, request)
        return None

    def require(self, request: HttpRequest, kind: RouteKind) -> Identity | None:
        if kind == RouteKind.HEALTH:
            return None
        if kind == RouteKind.DENY or "X-API-Key" in request.headers or "Authorization" in request.headers:
            raise SSOError("ACCESS_DENIED", 403)
        config = settings.SSO_CONFIG
        headers = getattr(request, "scope", {}).get("headers", request.headers.items())
        principal = request.sso_principal = AccessVerifier(config).verify_headers(headers)
        if request.method not in ("GET", "HEAD"):
            # DRF views are csrf_exempt even for anonymous POSTs. Check a non-exempt
            # callback explicitly, including before opening a new session.
            csrf = CsrfViewMiddleware(lambda r: None)
            if request.headers.get("Origin") != config.web_url or csrf.process_view(request, failure, (), {}):
                raise SSOError("ACCESS_DENIED", 403)
        if kind == RouteKind.BOOTSTRAP:
            return None
        admin = kind in (RouteKind.ADMIN, RouteKind.ADMIN_LOGIN)
        if request.path.startswith("/api/instances/") != admin:
            raise SSOError("ACCESS_DENIED", 403)
        if kind == RouteKind.SELF and request.resolver_match.route == "auth/sign-out/":
            return logout_identity(request, principal)
        if kind == RouteKind.ADMIN_LOGIN:
            actor = linked_identity(principal)
            if request.POST.get("email", "").strip().lower() != principal.email:
                raise SSOError("ACCESS_DENIED", 403)
        else:
            actor = require_session(request, principal, admin=admin)
        if admin:
            require_admin(actor)
        elif kind == RouteKind.MEMBER:
            match = request.resolver_match
            project = match.kwargs.get("project_id")
            if match.route == "api/workspaces/<str:slug>/projects/<uuid:pk>/":
                project = match.kwargs["pk"]
            restoring = (
                request.method == "DELETE"
                and match.route == "api/workspaces/<str:slug>/projects/<uuid:project_id>/archive/"
            )
            scope = Scope.resolve(match.kwargs["slug"], project, allow_archived=restoring)
            require_member(actor, scope, allow_archived=restoring)
        return actor
