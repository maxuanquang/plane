/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// types
import type { ConnectionAuth, PageGrant } from "@/lib/company-sso";
import { logger } from "@plane/logger";
import type { IUser } from "@plane/types";
// services
import { AppError } from "@/lib/errors";
import { APIService } from "@/services/api.service";

// Older slugs predate the [\w-] rule (some hold dots), so refuse only what could change an API path.
const WORKSPACE_SLUG_PATTERN = /^(?!\.{1,2}$)[^/\\?#%\p{Cc}]+$/u;

export class UserService extends APIService {
  currentUserConfig() {
    return {
      url: `${this.baseURL}/api/users/me/`,
    };
  }

  async currentUser(cookie: string | ConnectionAuth): Promise<IUser> {
    return this.get("/api/users/me/", {
      headers: typeof cookie === "string" ? { Cookie: cookie } : cookie.headers,
    })
      .then((response) => response?.data)
      .catch((error) => {
        const appError = new AppError(error, {
          context: { operation: "currentUser" },
        });
        logger.error("Failed to fetch current user", appError);
        throw appError;
      });
  }

  /**
   * Asks Django whether the cookie's user may open a page, and returns the page's project and whether the user
   * may only read it. Rejects (404) when they may not. Both ids go into the URL path: the slug is encoded, and
   * the page id must be a UUID.
   */
  async getPageAccess(
    cookie: string | ConnectionAuth,
    workspaceSlug: string,
    pageId: string,
    action: "view" | "edit" = "view",
    pdf = false
  ): Promise<Partial<PageGrant> & { project_id: string }> {
    if (
      typeof workspaceSlug !== "string" ||
      !WORKSPACE_SLUG_PATTERN.test(workspaceSlug) ||
      typeof pageId !== "string" ||
      !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(pageId)
    ) {
      throw new AppError("Invalid workspace slug or page id", { code: "INVALID_PAGE_REFERENCE" });
    }
    const url = `/api/workspaces/${encodeURIComponent(workspaceSlug)}/pages/${pageId}/live-access/`;
    const config = { headers: typeof cookie === "string" ? { Cookie: cookie } : cookie.headers, params: { action } };
    const response = pdf ? await this.post(url, {}, config) : await this.get(url, config);
    return response.data;
  }

  /**
   * Whether the cookie's user is an active member of the workspace. The API answers a non-member with an empty
   * row, so only a row with an id counts. Rejects when the API refuses or fails; the caller maps that.
   */
  async isWorkspaceMember(cookie: string | ConnectionAuth, workspaceSlug: string): Promise<boolean> {
    if (typeof workspaceSlug !== "string" || !WORKSPACE_SLUG_PATTERN.test(workspaceSlug)) return false;
    const response = await this.get(`/api/workspaces/${encodeURIComponent(workspaceSlug)}/workspace-members/me/`, {
      headers: typeof cookie === "string" ? { Cookie: cookie } : cookie.headers,
    });
    return typeof response?.data?.id === "string";
  }
}
