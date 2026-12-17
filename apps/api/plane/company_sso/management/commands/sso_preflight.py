# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import hashlib
import json
import os
from types import SimpleNamespace

from django.conf import settings
from django.contrib.auth.hashers import identify_hasher
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS
from django.db.models import Count, Exists, F, OuterRef
from django.db.models.functions import Lower, Trim
from django.urls import URLResolver, get_resolver
from django.utils import timezone

from plane.company_sso.invitations import InvitationService
from plane.company_sso.models import Invitation
from plane.company_sso.routes import route_kind
from plane.db.models import (
    APIToken,
    DeployBoard,
    ProjectMember,
    ProjectMemberInvite,
    User,
    Webhook,
    Workspace,
    WorkspaceIntegration,
    WorkspaceMember,
    WorkspaceMemberInvite,
)
from plane.db.models.project import ProjectDeployBoard
from plane.db.models.session import Session
from plane.license.models import Instance, InstanceAdmin

# Pin the reviewed resolver tree including denied endpoints, order and action bindings.
# Changes require a route-by-route review before replacing this digest.
REVIEWED_ROUTES = "3d8e3fae9b9061d7028b2b27697be88b7883684382a639ad478880460edbfeaf"


def route_inventory(resolver, prefix=""):
    for entry in resolver.url_patterns:
        pattern = prefix + str(entry.pattern)
        if isinstance(entry, URLResolver):
            yield from route_inventory(entry, pattern)
            continue
        func = entry.callback
        target = getattr(func, "cls", getattr(func, "view_class", func))
        match = SimpleNamespace(func=func, route=pattern)
        actions = getattr(func, "actions", {})
        methods = (
            set(getattr(target, "http_method_names", ()))
            | set(actions)
            | {"get", "head", "options", "post", "put", "patch", "delete", "trace"}
        )
        for method in sorted(methods):
            action = actions.get(method)
            if method == "head" and action is None:
                action = actions.get("get")
            yield (
                pattern,
                target.__module__,
                target.__qualname__,
                method,
                action,
                hasattr(target, method),
                route_kind(match, method.upper()).name,
            )


def route_digest():
    return hashlib.sha256(json.dumps(list(route_inventory(get_resolver()))).encode()).hexdigest()


def rows(model):
    return model.objects.using(DEFAULT_DB_ALIAS)


def invitation_sets(source):
    if source == "legacy":
        return [rows(model).filter(deleted_at__isnull=True) for model in (WorkspaceMemberInvite, ProjectMemberInvite)]
    return [rows(Invitation).filter(closed_at__isnull=True)]


def admin_password_configured(user):
    # A recognized, usable hash is necessary. Operators must still exercise
    # the actual admin sign-in flow before admitting traffic.
    if not user.password or not user.has_usable_password():
        return False
    try:
        identify_hasher(user.password).safe_summary(user.password)
    except (ValueError, TypeError, AssertionError, IndexError, KeyError):
        return False
    return True


def findings(expected_mode):
    if expected_mode not in ("off", "required"):
        return {"invalid_mode": 1}
    config = settings.SSO_CONFIG
    errors = {}
    for field in ("MODE", "EXPECTED_MODE", "API_MODE", "WORKER_MODE", "LIVE_MODE", "PROXY_MODE", "MAIL_REVIEW"):
        if os.environ.get("SSO_" + field) != expected_mode:
            errors[field.lower()] = 1
    if config.mode != expected_mode:
        errors["django_mode"] = 1
    if route_digest() != REVIEWED_ROUTES:
        errors["routes_changed"] = 1
    if expected_mode == "off":
        errors["sso_invitations"] = invitation_sets("sso")[0].count()
    else:
        if not config.web_url or os.environ.get("SSO_LIVE_WEB_URL") != config.web_url:
            errors["live_origin"] = 1
        cookie = settings.SESSION_COOKIE_NAME
        if (
            not cookie
            or cookie == settings.ADMIN_SESSION_COOKIE_NAME
            or os.environ.get("SSO_LIVE_SESSION_COOKIE_NAME") != cookie
        ):
            errors["live_cookie"] = 1
        errors["duplicate_emails"] = (
            rows(User)
            .exclude(email__isnull=True)
            .order_by()
            .values(normalized=Lower(Trim("email")))
            .annotate(n=Count("id"))
            .filter(n__gt=1)
            .count()
        )
        errors["legacy_invitations"] = sum(q.count() for q in invitation_sets("legacy"))
        errors["reserved_slugs"] = (
            rows(Workspace)
            .annotate(key=Lower("slug"))
            .filter(key__in=("auth", "api", "static", "live", "spaces", "god-mode"))
            .count()
        )
        admins = rows(InstanceAdmin).filter(role=20)
        eligible = InvitationService(config)._eligible().values("user_id")
        errors["unlinked_admins"] = admins.exclude(user_id__in=eligible).count()
        candidates = admins.filter(instance=rows(Instance).first(), user_id__in=eligible).select_related("user")
        if not any(admin_password_configured(admin.user) for admin in candidates):
            errors["missing_admin"] = 1
        membership = rows(WorkspaceMember).filter(
            workspace_id=OuterRef("workspace_id"),
            member_id=OuterRef("member_id"),
            is_active=True,
            workspace__deleted_at__isnull=True,
        )
        errors["orphan_members"] = (
            rows(ProjectMember)
            .filter(is_active=True)
            .exclude(Exists(membership), project__workspace_id=F("workspace_id"))
            .count()
        )
        errors["published_spaces"] = (
            rows(DeployBoard).filter(is_disabled=False).count() + rows(ProjectDeployBoard).count()
        )
        errors["integrations"] = (
            rows(WorkspaceIntegration).count()
            + rows(APIToken).filter(is_active=True).count()
            + rows(Webhook).filter(is_active=True).count()
        )
    return {code: n for code, n in errors.items() if n}


def preflight(expected_mode: str) -> list[str]:
    return list(findings(expected_mode))


class Command(BaseCommand):
    help = "Check isolated release evidence and primary data before admitting traffic."

    def add_arguments(self, parser):
        parser.add_argument("--expected-mode", choices=("off", "required"), required=True)

    def handle(self, *args, **options):
        errors = findings(options["expected_mode"])
        sessions = rows(Session).filter(expire_date__gt=timezone.now(), user_id__isnull=False).count()
        self.stdout.write(json.dumps({"errors": errors, "unexpired_sessions": sessions}, sort_keys=True))
        if errors:
            raise CommandError("SSO preflight failed")
