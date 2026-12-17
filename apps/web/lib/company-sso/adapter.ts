/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { AxiosAdapter, AxiosResponse } from "axios";
import axios, { getAdapter, isAxiosError, isCancel } from "axios";
import type { Session } from "./session.ts";

function responseBody(response: AxiosResponse) {
  try {
    const body = typeof response.data === "string" ? JSON.parse(response.data) : response.data;
    return body;
  } catch {
    return undefined;
  }
}

// Run below Axios' transformResponse so even validateStatus:null and shared services
// go through the same generation check before any caller can see a response.
export function createSessionAdapter(
  session: Session,
  origin: string,
  adapter: AxiosAdapter = getAdapter(axios.defaults.adapter!)
): AxiosAdapter {
  return async (config) => {
    const url = new URL(axios.getUri(config), origin);
    const local = url.origin === origin;
    const method = config.method?.toUpperCase() ?? "GET";
    const signal = config.signal as AbortSignal | undefined;
    const dispatch = async (retried: boolean): Promise<AxiosResponse> => {
      const ticket = await session.whenChecked();
      session.verify(ticket);
      config.signal = signal ? AbortSignal.any([signal, ticket.signal]) : ticket.signal;
      if (local && method !== "GET" && method !== "HEAD") config.headers.set("X-CSRFToken", ticket.csrf);
      let response: AxiosResponse;
      let failure: unknown;
      try {
        response = await adapter(config);
      } catch (error) {
        session.verify(ticket);
        if (!isAxiosError(error) || !error.response) {
          if (local && !isCancel(error)) session.resetSession();
          throw error;
        }
        response = error.response;
        failure = error;
      }
      // A request may have been dispatched before focus/online triggered another
      // session check. An unchanged storage marker alone cannot prove continuity.
      await session.whenChecked();
      session.verify(ticket);
      // Django supplies its default HTML content type even for an empty 204.
      const noContent = response.status === 204 && (response.data == null || response.data === "");
      if (local && !noContent && /text\/html/i.test(String(response.headers["content-type"] ?? ""))) {
        session.resetSession();
        throw new Error("Invalid session response");
      }
      // Issuing an invitation may require the recipient to log in first.
      // Elsewhere LINK_REQUIRED concerns the signed-in account itself.
      const issuingInvitation =
        method === "POST" &&
        url.pathname.startsWith("/api/company-sso/v1/workspaces/") &&
        url.pathname.endsWith("/invitations/");
      if (local && response.status === 409 && !issuingInvitation && responseBody(response)?.code === "LINK_REQUIRED") {
        session.resetSession(responseBody(response));
        throw new Error("Session unavailable");
      }
      if (local && response.status === 401) {
        const details = responseBody(response);
        if (details?.code !== "SESSION_EXPIRED") {
          session.resetSession(details);
          throw new Error("Session unavailable");
        }
        await session.expired(ticket, method, retried, details);
        return dispatch(true);
      }
      // currentUser opts out of Axios status validation for the CE sign-in page.
      if (local && method === "GET" && url.pathname === "/api/users/me/") {
        const id = responseBody(response)?.id;
        if (
          response.status !== 200 ||
          typeof id !== "string" ||
          !/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(id)
        ) {
          throw new Error("Invalid current user response");
        }
      }
      if (failure) throw failure;
      return response;
    };
    return dispatch(false);
  };
}
