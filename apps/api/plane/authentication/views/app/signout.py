# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.views import View
from django.contrib.auth import logout
from django.http import HttpResponseRedirect, HttpResponse
from plane.company_sso.lifecycle import required
from plane.company_sso.audit import audit_event
from django.utils import timezone

# Module imports
from plane.authentication.utils.host import user_ip, base_host
from plane.db.models import User


class SignOutAuthEndpoint(View):
    def post(self, request):
        if required():
            actor = request.sso_identity
            if actor is None:
                return HttpResponse(status=204)
            logout(request)
            audit_event(
                action="logout",
                reason="sign_out",
                result="success",
                request_id=request.sso_request_id,
                identity_id=actor.pk,
                user_id=actor.user_id,
            )
            return HttpResponse(status=204)
        # Get user
        try:
            user = User.objects.get(pk=request.user.id)
            user.last_logout_ip = user_ip(request=request)
            user.last_logout_time = timezone.now()
            user.save()
            # Log the user out
            logout(request)
            return HttpResponseRedirect(base_host(request=request, is_app=True))
        except Exception:
            return HttpResponseRedirect(base_host(request=request, is_app=True))
