/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ConnectionAuth } from "@/lib/company-sso";
import { env } from "@/env";
import { AppError } from "@/lib/errors";
import { PageService } from "./extended.service";

interface ProjectPageServiceParams {
  workspaceSlug: string | null;
  projectId: string | null;
  auth?: ConnectionAuth;
  cookie: string | null;
  [key: string]: unknown;
}

export class ProjectPageService extends PageService {
  protected basePath: string;

  constructor(params: ProjectPageServiceParams) {
    super();
    const { workspaceSlug, projectId } = params;
    if (!workspaceSlug || !projectId) throw new AppError("Missing required fields.");
    // validate cookie
    if (env.SSO_MODE === "required") {
      if (!params.auth) throw new AppError("Missing credentials");
      for (const [key, value] of Object.entries(params.auth.headers)) this.setHeader(key, value);
    } else if (!params.cookie) throw new AppError("Cookie is required.");
    // set cookie
    else this.setHeader("Cookie", params.cookie);
    // set base path
    this.basePath = `/api/workspaces/${encodeURIComponent(workspaceSlug)}/projects/${encodeURIComponent(projectId)}`;
  }
}
