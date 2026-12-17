/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { AxiosAdapter, AxiosResponse } from "axios";
import axios, { getAdapter, isAxiosError, isCancel } from "axios";
import type { Session } from "./session.ts";

function expired(response: AxiosResponse) {
  try {
    const body = typeof response.data === "string" ? JSON.parse(response.data) : response.data;
    return body?.code === "SESSION_EXPIRED";
  } catch {
    return false;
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
      session.verify(ticket);
      if (local && /text\/html/i.test(String(response.headers["content-type"] ?? ""))) {
        session.resetSession();
        throw new Error("Invalid session response");
      }
      if (local && response.status === 401) {
        if (!expired(response)) {
          session.resetSession();
          throw new Error("Session unavailable");
        }
        await session.expired(ticket, method, retried);
        return dispatch(true);
      }
      if (failure) throw failure;
      return response;
    };
    return dispatch(false);
  };
}
