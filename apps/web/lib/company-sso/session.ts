/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { safeFailure } from "./failure.ts";
import type { SessionFailure } from "./failure.ts";

export type SessionInput = { code: string; seen: boolean; method: string; retried: boolean };
export function decideSession({ code, seen, method, retried }: SessionInput) {
  if (method.toUpperCase() !== "GET" || retried) return "stop";
  if (code === "NO_SESSION" && !seen) return "initial";
  if (code === "SESSION_EXPIRED") return "resume";
  return "prompt";
}
export const canApply = (start: number, current: number) => start === current;

type Environment = {
  read: () => string | null;
  write: (marker: string) => void;
  request: (url: string, options: RequestInit) => Promise<Response>;
  nextPath?: () => string;
};
type Ticket = { generation: number; revision: number; signal: AbortSignal; csrf: string };
type Status = "loading" | "ready" | "prompt" | "pending" | "out";
type Destination = { state: "waiting" | "invited" | "active"; redirect_to: string };
const endpoint = "/api/company-sso/v1/session/";

export class Session {
  private env: Environment;
  private marker: string | null;
  private generation = 0;
  private revision = 0;
  private csrf = "";
  private controller = new AbortController();
  private editors = new AbortController();
  get editorSignal() {
    return this.editors.signal;
  }
  private disposeSession() {
    this.editors.abort();
    this.editors = new AbortController();
  }
  async verifyPage(
    signal: AbortSignal,
    userId: string,
    workspaceSlug: string,
    projectId: string | undefined,
    docId: string
  ) {
    if (!projectId || !workspaceSlug || !userId || !docId || signal.aborted) return false;
    const ticket = await this.whenChecked();
    if (signal.aborted) return false;
    const url =
      "/api/workspaces/" +
      encodeURIComponent(workspaceSlug) +
      "/pages/" +
      encodeURIComponent(docId) +
      "/live-access/?action=view";
    const response = await this.send(ticket.generation, url);
    if (signal.aborted) return false;
    if (!response.ok) {
      if (response.status === 401 || response.status === 409) {
        const details = await this.json(response).catch(() => undefined);
        this.verify(ticket);
        if (response.status === 401 || details?.code === "LINK_REQUIRED") this.resetSession(details);
      }
      return false;
    }
    const grant = await this.json(response);
    this.verify(ticket);
    if (signal.aborted) return false;
    if (grant?.user_id !== userId) {
      this.lockTab();
      return false;
    }
    return (
      grant.project_id === projectId &&
      typeof grant.read_only === "boolean" &&
      Number.isSafeInteger(grant.effective_until) &&
      grant.effective_until > Date.now() / 1000
    );
  }
  private checking?: Promise<void>;
  private resuming?: Promise<void>;
  private listeners = new Set<() => void>();
  status: Status = "loading";
  destination?: Destination;
  failure?: SessionFailure;
  constructor(env: Environment) {
    this.env = env;
    this.marker = env.read();
    if (this.marker && !this.marker.startsWith("seen:")) this.status = this.lockStatus();
  }
  private lockStatus() {
    return this.marker === "pending" || this.marker === "out" ? this.marker : "prompt";
  }
  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };
  private publish(status: Status) {
    this.status = status;
    this.listeners.forEach((listener) => listener());
  }
  private mark(value: string) {
    this.env.write(value);
    this.marker = value;
  }
  private clear() {
    this.generation++;
    this.disposeSession();
    this.controller.abort();
    this.controller = new AbortController();
    this.csrf = "";
    this.destination = undefined;
    this.failure = undefined;
    this.checking = undefined;
    this.resuming = undefined;
  }
  sync = () => {
    const current = this.env.read();
    if (current === this.marker) return;
    this.clear();
    this.marker = current;
    this.publish(this.lockStatus());
  };
  lockTab() {
    this.clear();
    this.publish("prompt");
  }
  get verifying() {
    return this.status === "ready" && Boolean(this.checking);
  }
  async whenChecked() {
    await this.checking;
    await this.resuming;
    return this.ticket();
  }
  resetSession = (details?: unknown) => {
    this.sync();
    if (this.status !== "ready" && this.status !== "loading") return;
    this.clear();
    this.failure = safeFailure(details);
    this.mark("prompt");
    this.publish("prompt");
  };
  private assertCurrent(generation: number) {
    this.sync();
    if (!canApply(generation, this.generation)) throw new Error("Session changed");
  }
  ticket(): Ticket {
    this.sync();
    if (this.status !== "ready") throw new Error("Session locked");
    return { generation: this.generation, revision: this.revision, signal: this.controller.signal, csrf: this.csrf };
  }
  verify(ticket: Ticket) {
    this.assertCurrent(ticket.generation);
  }
  private async send(generation: number, url: string, data?: object) {
    this.assertCurrent(generation);
    const response = await this.env.request(url, {
      credentials: "same-origin",
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.any([this.controller.signal, AbortSignal.timeout(15000)]),
      ...(data
        ? {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRFToken": this.csrf },
            body: JSON.stringify(data),
          }
        : {}),
    });
    this.assertCurrent(generation);
    return response;
  }
  private async json(response: Response) {
    if (!response.headers.get("Content-Type")?.includes("application/json")) throw new Error("Expected JSON");
    return response.json();
  }
  private async token(generation: number) {
    const response = await this.send(generation, "/auth/get-csrf-token/");
    const data = await this.json(response);
    this.assertCurrent(generation);
    if (!response.ok) this.resetSession(data);
    if (!response.ok || typeof data.csrf_token !== "string" || !data.csrf_token) throw new Error("Invalid CSRF token");
    this.csrf = data.csrf_token;
  }
  private async accept(generation: number, response: Response) {
    const data = await this.json(response);
    this.assertCurrent(generation);
    if (!response.ok) {
      this.resetSession(data);
      throw new Error("Session unavailable");
    }
    if (
      !["active", "invited", "waiting"].includes(data.state) ||
      typeof data.redirect_to !== "string" ||
      !/^\/[\w-]+(?:\/[\w-]+)*$/.test(data.redirect_to)
    )
      throw new Error("Invalid session");
    await this.token(generation);
    this.assertCurrent(generation);
    if (!this.marker?.startsWith("seen:")) this.mark("seen:" + crypto.randomUUID());
    this.destination = data;
    this.publish("ready");
  }
  private async open(generation: number, intent: "initial" | "resume" | "interactive") {
    if (intent !== "resume") this.mark("prompt");
    await this.token(generation);
    const response = await this.send(generation, endpoint, { intent, next_path: this.env.nextPath?.() ?? "/" });
    await this.accept(generation, response);
    this.revision++;
  }
  private resume(generation: number) {
    if (!this.resuming) this.disposeSession();
    return (this.resuming ??= this.open(generation, "resume")
      .catch((error) => {
        if (generation === this.generation) this.resetSession();
        throw error;
      })
      .finally(() => {
        if (generation === this.generation) this.resuming = undefined;
      }));
  }
  async expired(ticket: Ticket, method: string, retried: boolean, details?: unknown) {
    this.verify(ticket);
    if (decideSession({ code: "SESSION_EXPIRED", seen: true, method, retried }) !== "resume") {
      this.resetSession(details);
      throw new Error("Session expired");
    }
    if (ticket.revision === this.revision) await this.resume(ticket.generation);
    this.verify(ticket);
  }
  private async inspect(generation: number, revision: number) {
    const response = await this.send(
      generation,
      endpoint + "?next_path=" + encodeURIComponent(this.env.nextPath?.() ?? "/")
    );
    if (response.ok) return this.accept(generation, response);
    const details = await this.json(response);
    const { code } = details;
    this.assertCurrent(generation);
    if (response.status === 401) {
      const action = decideSession({ code, seen: !!this.marker, method: "GET", retried: false });
      if (action === "initial") return this.open(generation, action);
      if (action === "resume") return revision === this.revision ? this.resume(generation) : undefined;
    }
    this.resetSession(details);
  }
  check = () => {
    this.sync();
    if (this.status !== "loading" && this.status !== "ready") return Promise.resolve();
    const generation = this.generation;
    if (this.checking) return this.checking;
    this.disposeSession();
    const check = this.inspect(generation, this.revision)
      .catch(() => {
        if (generation === this.generation) this.resetSession();
      })
      .finally(() => {
        if (generation === this.generation) {
          this.checking = undefined;
          this.publish(this.status);
        }
      });
    this.checking = check;
    if (this.status === "ready") this.publish(this.status);
    return check;
  };
  async login() {
    this.sync();
    if (this.status !== "prompt" && this.status !== "out") return;
    this.clear();
    this.publish("loading");
    const generation = this.generation;
    this.checking = this.open(generation, "interactive")
      .catch(() => {
        if (generation === this.generation) this.resetSession();
      })
      .finally(() => {
        if (generation === this.generation) {
          this.checking = undefined;
          this.publish(this.status);
        }
      });
    await this.checking;
  }
  async logout() {
    this.sync();
    if (this.status !== "ready" && this.status !== "pending") return;
    this.clear();
    this.mark("pending");
    this.publish("pending");
    const generation = this.generation;
    try {
      await this.token(generation);
      const response = await this.send(generation, "/auth/sign-out/", {});
      this.assertCurrent(generation);
      if (response.status !== 204) return;
      this.csrf = "";
      this.mark("out");
      this.publish("out");
    } catch {
      // Leave the lock in place until the server confirms sign-out.
    }
  }
}
