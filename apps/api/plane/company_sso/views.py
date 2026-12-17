# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
import math

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.views import View

from plane.authentication.rate_limit import AuthenticationThrottle

from .errors import SSOError
from .guard import failure
from .invitations import InvitationService
from .lifecycle import required
from .scopes import Scope
from .sessions import open_session
from .state import AccessState


def body(request, *fields, optional=()):
    try:
        data = json.loads(request.body)
    except (ValueError, RecursionError):
        raise SSOError("INVALID_REQUEST", 400) from None
    if (
        request.content_type != "application/json"
        or not isinstance(data, dict)
        or not set(fields) <= data.keys()
        or data.keys() - set(fields) - set(optional)
    ):
        raise SSOError("INVALID_REQUEST", 400)
    return data


def summary(invitation):
    return {"id": invitation.pk, "revision": invitation.revision, "expires_at": invitation.expires_at}


def listing(rows, *, managed=False):
    result = []
    for row in rows.select_related("workspace", "project__workspace", "inviter__user", "invitee__user"):
        workspace = row.workspace or row.project.workspace
        item = {
            **summary(row),
            "role": row.role,
            "workspace_name": workspace.name,
            "workspace_slug": workspace.slug,
            "project_id": row.project_id,
            "project_name": row.project.name if row.project_id else None,
            "inviter_name": row.inviter.user.display_name,
        }
        if managed:
            item["email"] = row.invitee.user.email
        result.append(item)
    return JsonResponse(result, safe=False)


class SSOView(View):
    def dispatch(self, request, *args, **kwargs):
        if not required():
            return HttpResponse(status=404)
        if request.method not in ("GET", "HEAD"):
            throttle = AuthenticationThrottle()
            if not throttle.allow_request(request, self):
                response = failure(SSOError("RATE_LIMITED", 429), request)
                response["Retry-After"] = str(math.ceil(throttle.wait() or 60))
                return response
        self.service = InvitationService(settings.SSO_CONFIG, request_id=request.sso_request_id)
        try:
            return super().dispatch(request, *args, **kwargs)
        except SSOError as error:
            return failure(error, request)


class SessionView(SSOView):
    def get(self, request):
        return JsonResponse(AccessState.read(request.sso_identity, request.GET.get("next_path", "/")))

    def post(self, request):
        payload = body(request, "intent", optional=("next_path",))
        path = payload.get("next_path", "/")
        if not isinstance(path, str):
            raise SSOError("INVALID_REQUEST", 400)
        request.sso_identity = open_session(request, payload["intent"])
        return JsonResponse(AccessState.read(request.sso_identity, path))


class MineView(SSOView):
    def get(self, request):
        return listing(self.service.visible(request.sso_identity, None))


class AcceptView(SSOView):
    def post(self, request, id):
        self.service.accept(request.sso_identity, id, body(request, "revision")["revision"])
        return HttpResponse(status=204)


class ManageView(SSOView):
    def get(self, request, slug, project_id=None):
        return listing(self.service.visible(request.sso_identity, Scope.resolve(slug, project_id)), managed=True)

    def post(self, request, slug, project_id=None):
        emails = body(request, "emails")["emails"]
        if not isinstance(emails, list) or any(
            not isinstance(entry, dict) or entry.keys() != {"email", "role"} for entry in emails
        ):
            raise SSOError("INVALID_REQUEST", 400)
        rows = self.service.issue(request.sso_identity, Scope.resolve(slug, project_id), emails)
        return JsonResponse([summary(row) for row in rows], safe=False, status=201)


class DetailView(SSOView):
    def patch(self, request, slug, id):
        payload = body(request, "role", "revision")
        row = self.service.revise(request.sso_identity, id, scope=Scope.resolve(slug), **payload)
        return JsonResponse(summary(row))

    def delete(self, request, slug, id, project_id=None):
        self.service.revoke(request.sso_identity, id, scope=Scope.resolve(slug, project_id))
        return HttpResponse(status=204)
