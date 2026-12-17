/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

const codes = new Set([
  "INVALID_REQUEST",
  "NO_SESSION",
  "SESSION_EXPIRED",
  "IDENTITY_CHANGED",
  "INVALID_ASSERTION",
  "ACCESS_DENIED",
  "NOT_FOUND",
  "LINK_REQUIRED",
  "INVITE_CHANGED",
  "INVITE_UNAVAILABLE",
  "RATE_LIMITED",
  "IDENTITY_UNAVAILABLE",
]);

// Only carry a known reason and a server-generated UUID across a session reset.
export function safeFailure(data: unknown) {
  if (!data || typeof data !== "object" || !("code" in data) || typeof data.code !== "string" || !codes.has(data.code))
    return undefined;
  const id = "request_id" in data ? data.request_id : undefined;
  const request_id =
    typeof id === "string" && /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(id) ? id : undefined;
  return { code: data.code, request_id };
}

export type SessionFailure = NonNullable<ReturnType<typeof safeFailure>>;
