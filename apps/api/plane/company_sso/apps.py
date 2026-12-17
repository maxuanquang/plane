# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.apps import AppConfig
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


class CompanySSOConfig(AppConfig):
    name = "plane.company_sso"

    def ready(self):
        if settings.SSO_CONFIG.mode == "required" and (
            not settings.SESSION_COOKIE_NAME or settings.SESSION_COOKIE_NAME == settings.ADMIN_SESSION_COOKIE_NAME
        ):
            raise ImproperlyConfigured("SSO requires distinct web and admin cookie names")
