/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { safeFailure } from "./failure.ts";

export type Invitation = {
  id: string;
  revision: number;
  expires_at: string;
  role: number;
  workspace_name: string;
  workspace_slug: string;
  project_id: string | null;
  project_name: string | null;
  inviter_name: string;
};

export type InvitationScope = { workspaceSlug: string; projectId?: string };

export function invitationsPath(scope?: InvitationScope) {
  const root = "/api/company-sso/v1/";
  if (!scope) return root + "invitations/";
  const project = scope.projectId ? `projects/${encodeURIComponent(scope.projectId)}/` : "";
  return `${root}workspaces/${encodeURIComponent(scope.workspaceSlug)}/${project}invitations/`;
}

export function acceptBody(revision: number) {
  return { revision };
}
type RequestSpec = { path: string; method: "POST"; body: { revision: number } };
export function invitationAction(action: "defer" | "accept", id: string, revision: number): RequestSpec | null {
  return action === "defer"
    ? null
    : { path: `${invitationsPath()}${encodeURIComponent(id)}/accept/`, method: "POST", body: acceptBody(revision) };
}

export function invitationDestination({
  workspace_slug,
  project_id,
}: Pick<Invitation, "workspace_slug" | "project_id">) {
  const projects = `/${encodeURIComponent(workspace_slug)}/projects`;
  return project_id ? `${projects}/${encodeURIComponent(project_id)}/issues` : projects;
}

export function inboxState(state: "waiting" | "invited" | "active" | undefined, count: number) {
  if (count) return "invited";
  return state === "active" ? "empty" : "waiting";
}

export function invitationError(status?: number, code?: string) {
  if (status !== 409) return "failed";
  return code === "LINK_REQUIRED" ? "first_login" : "review";
}

export function invitationFailure(status?: number, data?: unknown) {
  const details = safeFailure(data);
  return { message: invitationError(status, details?.code), request_id: details?.request_id } as const;
}

// A synchronous lock also covers clicks before React renders disabled controls.
export function singleFlight() {
  let busy = false;
  return async (operation: () => Promise<void>) => {
    if (busy) return;
    busy = true;
    try {
      await operation();
    } finally {
      busy = false;
    }
  };
}

// CE's effective permissions elevate workspace admins. SSO requires the
// stored project admin role (20) in this exact scope.
export function canManageProjectInvitations(
  permissions: Record<string, Record<string, number>>,
  workspaceSlug: string,
  projectId: string
) {
  return permissions[workspaceSlug]?.[projectId] === 20;
}
