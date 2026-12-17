/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { IncomingHttpHeaders } from "node:http";
import { env } from "@/env";
import { UserService } from "@/services/user.service";
import { AppError } from "./errors";

export type ConnectionAuth = {
  headers: Record<string, string>;
  workspaceSlug: string;
  userId?: string;
};
export type PageGrant = { user_id: string; project_id: string; read_only: boolean; effective_until: number };
export const uuidPattern = /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i;

function denied(): never {
  throw new AppError("Access denied", { code: "ACCESS_DENIED" });
}

export function connectionAuth(headers: IncomingHttpHeaders, workspaceSlug: string, pdf = false): ConnectionAuth {
  const assertion = headers["cf-access-jwt-assertion"];
  if (
    !env.WEB_URL ||
    headers.origin !== env.WEB_URL ||
    typeof assertion !== "string" ||
    !assertion ||
    assertion.includes(",")
  )
    denied();
  const cookies = headers.cookie?.split(";").map((v) => v.trim()) ?? [];
  const read = (key: string) => {
    const found = cookies.filter((v) => v.startsWith(key + "="));
    if (found.length !== 1 || !found[0].slice(key.length + 1)) denied();
    return found[0];
  };
  const session = read(env.SESSION_COOKIE_NAME);
  const csrf = read("csrftoken");
  const token = pdf ? headers["x-csrftoken"] : csrf.slice("csrftoken=".length);
  if (typeof token !== "string" || !token) denied();
  return {
    workspaceSlug,
    headers: {
      Cookie: session + "; " + csrf,
      Origin: env.WEB_URL,
      "X-CSRFToken": token,
      "Cf-Access-Jwt-Assertion": assertion,
    },
  };
}

export const nextCheckMs = (now: number, effectiveUntil: number) =>
  Math.max(0, Math.min(60000, (effectiveUntil - now) * 1000));

export async function getPageAccess(context: ConnectionAuth, pageId: string, pdf = false): Promise<PageGrant> {
  const access = await new UserService().getPageAccess(context, context.workspaceSlug, pageId, "view", pdf);
  if (
    !access ||
    typeof context.userId !== "string" ||
    !context.userId ||
    access.user_id !== context.userId ||
    typeof access.project_id !== "string" ||
    !uuidPattern.test(access.project_id) ||
    typeof access.read_only !== "boolean" ||
    typeof access.effective_until !== "number" ||
    !Number.isSafeInteger(access.effective_until) ||
    access.effective_until <= Date.now() / 1000
  )
    denied();
  return access as PageGrant;
}

export function watchAccess(until: number, check: () => Promise<number>, close: () => void) {
  let active = true;
  let timer: ReturnType<typeof setTimeout>;
  let deadline: ReturnType<typeof setTimeout>;
  function stop() {
    active = false;
    clearTimeout(timer);
    clearTimeout(deadline);
  }
  function reject() {
    if (active) {
      stop();
      close();
    }
  }
  function schedule() {
    if (!active) return;
    const now = Date.now() / 1000;
    if (until <= now) return reject();
    clearTimeout(deadline);
    // Reserve the last five seconds for the API. Never extend a grant while waiting.
    const remaining = nextCheckMs(now, until);
    deadline = setTimeout(reject, remaining);
    if (remaining <= 55000) return;
    timer = setTimeout(async () => {
      if (until <= Date.now() / 1000) return reject();
      try {
        until = Math.min(until, await check());
        schedule();
      } catch {
        reject();
      }
    }, 55000);
  }
  schedule();
  return stop;
}
