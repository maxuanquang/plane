# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
import logging
from datetime import UTC, datetime
from uuid import UUID

from django.db import DEFAULT_DB_ALIAS, transaction

logger = logging.getLogger(__name__)


def audit_event(
    *,
    action: str,
    reason: str,
    result: str,
    request_id: UUID,
    identity_id: UUID | None = None,
    user_id: UUID | None = None,
    operator_id: UUID | None = None,
    operator_uid: int | None = None,
) -> None:
    """Record fixed event codes and internal references after the current write commits."""
    event = {
        "utc": datetime.now(UTC).isoformat(),
        "action": action,
        "reason": reason,
        "result": result,
        "request_id": request_id,
        "identity_id": identity_id,
        "user_id": user_id,
        "operator_id": operator_id,
        "operator_uid": operator_uid,
    }
    transaction.on_commit(
        lambda: logger.warning("Company SSO audit %s", json.dumps(event, default=str)),
        using=DEFAULT_DB_ALIAS,
    )
