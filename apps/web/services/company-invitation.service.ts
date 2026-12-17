/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Invitation, InvitationScope } from "@/lib/company-sso/invitations";
import { invitationsPath, invitationAction } from "@/lib/company-sso/invitations";
import { APIService } from "./api.service";

class CompanyInvitationService extends APIService {
  async list(): Promise<Invitation[]>;
  async list(scope: InvitationScope): Promise<(Invitation & { email: string })[]>;
  async list(scope?: InvitationScope) {
    const response = await this.get(invitationsPath(scope));
    if (!Array.isArray(response.data)) throw new Error("Invalid invitations");
    return response.data;
  }
  async accept({ id, revision }: Invitation) {
    const spec = invitationAction("accept", id, revision);
    if (!spec) return;
    const response = await this.request({ method: spec.method, url: spec.path, data: spec.body });
    if (response.status !== 204) throw new Error("Invalid invitation response");
  }
  invite(scope: InvitationScope, email: string, role: number) {
    return this.post(invitationsPath(scope), { emails: [{ email, role }] });
  }
  revise(workspaceSlug: string, { id, revision }: Invitation, role: number) {
    return this.patch(`${invitationsPath({ workspaceSlug })}${encodeURIComponent(id)}/`, { role, revision });
  }
  revoke(scope: InvitationScope, id: string) {
    return this.delete(`${invitationsPath(scope)}${encodeURIComponent(id)}/`);
  }
}
export const invitations = new CompanyInvitationService("");
