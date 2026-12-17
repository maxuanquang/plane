# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.conf import settings
from django.contrib.auth import logout
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from plane.db.models import Session
from .sessions import has_workspace, open_session


@never_cache
@require_http_methods(["GET", "POST"])
def session(request):
    if settings.SSO_MODE != "required":
        return HttpResponse(status=404)
    if request.method == "POST" and not open_session(request):
        return HttpResponse(status=403)
    if not request.user.is_authenticated:
        return HttpResponse(status=401)
    return JsonResponse({"status": "active" if has_workspace(request.user.id) else "waiting"})


def sign_out(request):
    admin_key = request.COOKIES.get(settings.ADMIN_SESSION_COOKIE_NAME)
    if admin_key:
        Session.objects.filter(user_id=str(request.user.pk), session_key=admin_key).delete()
    logout(request)
    response = HttpResponseRedirect("/oauth2/sign_out")
    response.delete_cookie(
        settings.ADMIN_SESSION_COOKIE_NAME,
        path=settings.SESSION_COOKIE_PATH,
        domain=settings.SESSION_COOKIE_DOMAIN,
        samesite=settings.SESSION_COOKIE_SAMESITE,
    )
    return response
