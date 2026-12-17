# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from plane.company_sso.audit import logger
from plane.settings.production import LOGGING


def test_production_routes_sso_audit_to_json_console():
    assert LOGGING["disable_existing_loggers"]
    audit = LOGGING["loggers"][logger.name]
    assert audit["handlers"] == LOGGING["loggers"]["plane.authentication"]["handlers"] == ["console"]
    assert audit["propagate"] is False
    assert LOGGING["handlers"]["console"]["formatter"] == "json"
