/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export const cacheKey = (userId: string, workspaceId: string, docId: string) =>
  JSON.stringify(["plane.sso", userId, workspaceId, docId]);

export type DraftSession = {
  userId: string;
  workspaceId: string;
  signal: AbortSignal;
  verify: (docId: string) => Promise<boolean>;
};
