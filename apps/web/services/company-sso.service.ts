/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { AxiosAdapter } from "axios";
import { createSessionAdapter } from "@/lib/company-sso/adapter";
import { setSessionAdapter } from "@plane/services";
import { Session } from "@/lib/company-sso/session";

const key = "plane.sso.session";
export let companySession: Session | undefined;

function nextPath() {
  const path = window.location.pathname;
  if (/^\/(workspace-invitations|create-workspace|onboarding|sign-up|accounts)(\/|$)/.test(path)) return "/";
  if (path === "/") return new URLSearchParams(location.search).get("next_path") || "/";
  return path;
}

export function enableSSO() {
  if (!companySession) {
    companySession = new Session({
      read: () => localStorage.getItem(key),
      write: (value) => localStorage.setItem(key, value),
      request: (url, options) => fetch(url, options),
      nextPath,
    });
    sessionAdapter = createSessionAdapter(companySession, location.origin);
    setSessionAdapter(sessionAdapter);
  }
  return companySession;
}

export function resetSession() {
  companySession?.resetSession();
}

export let sessionAdapter: AxiosAdapter;
