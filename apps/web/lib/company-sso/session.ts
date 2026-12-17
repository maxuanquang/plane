/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export type SessionMode = "off" | "waiting" | "active";

const requestOptions: RequestInit = {
  credentials: "include",
  cache: "no-store",
  referrerPolicy: "no-referrer",
  redirect: "error",
};

// Only the deployment mode is shared with CE's Axios interceptors. Account and membership
// data never survive a full navigation. The app is not mounted until the probe completes.
let required = false;
export function isCompanySSO() {
  return required;
}

export async function bootstrapSession(baseURL: string, request = fetch): Promise<SessionMode> {
  const endpoint = baseURL + "/api/company-sso/v1/session/";
  let response = await request(endpoint, requestOptions);
  required = response.status !== 404;
  if (!required) return "off";

  if (response.status === 401) {
    const csrf = await request(baseURL + "/auth/get-csrf-token/", requestOptions);
    if (!csrf.ok) throw new Error("CSRF unavailable");
    const token = (await csrf.json()).csrf_token;
    if (typeof token !== "string" || !token) throw new Error("Missing CSRF token");
    response = await request(endpoint, {
      ...requestOptions,
      method: "POST",
      headers: { "X-CSRFToken": token },
    });
  }
  if (!response.ok) throw new Error("Session unavailable");
  const { status } = await response.json();
  if (status !== "waiting" && status !== "active") throw new Error("Invalid session");
  return status;
}

export async function sameUser(baseURL: string, userId: string, request = fetch) {
  const response = await request(baseURL + "/api/users/me/", requestOptions);
  return response.ok && (await response.json()).id === userId;
}

export function pageFor(mode: SessionMode, pathname: string, search: string) {
  if (mode === "off") return "render";
  const path = pathname.replace(/\/+$/, "").toLowerCase();
  if (path === "/workspace-invitations") return new URLSearchParams(search).get("token") ? "render" : "reopen";
  if (path === "/invitations") return "render";
  if (mode === "waiting") return "waiting";
  if (["", "/sign-up", "/onboarding", "/create-workspace"].includes(path) || path.startsWith("/accounts/"))
    return "home";
  return "render";
}

export function loginPath(sso: boolean, pathname: string, search: string) {
  if (sso) return /^\/workspace-invitations\/?$/i.test(pathname) ? "/workspace-invitations/" : "/";
  return pathname === "/" ? null : "/?next_path=" + encodeURIComponent(pathname + search);
}

export function invitationResult(accepted: boolean, slug?: string) {
  return accepted && slug && /^[\p{L}\p{N}_-]+$/u.test(slug) ? "/" + slug : "/";
}
