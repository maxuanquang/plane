/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { once } from "node:events";
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";
import { HocuspocusProvider } from "@hocuspocus/provider";
import { Hocuspocus } from "@hocuspocus/server";
import { WebSocketServer } from "ws";
import type * as Y from "yjs";
import { Effect } from "effect";
import sharp from "sharp";
import { Database } from "@/extensions/database";
import { onAuthenticate } from "@/lib/auth";
import { beforeCompanyMessage } from "@/lib/company-write";
import { env } from "@/env";
import { ProjectPageService } from "@/services/page/project-page.service";
import { PdfExportService } from "@/services/pdf-export/pdf-export.service";
import { expect, test, vi, afterEach } from "vitest";
import { nextCheckMs, connectionAuth, watchAccess } from "@/lib/company-sso";

vi.mock("@/env", () => ({
  env: {
    API_BASE_URL: "http://api",
    WEB_URL: "https://plane.example",
    SSO_MODE: "required",
    SESSION_COOKIE_NAME: "session-id",
  },
}));
afterEach(() => {
  vi.useRealTimers();
});
test("revocation is per connection", () => {
  expect(nextCheckMs(100, 200)).toBe(60000);
  expect(nextCheckMs(100, 104)).toBe(4000);
  expect(nextCheckMs(105, 104)).toBe(0);
});
test("only web and CSRF cookies travel to API", () => {
  const auth = connectionAuth(
    {
      cookie: "session-id=test; admin-session-id=no; csrftoken=testcsrf",
      origin: "https://plane.example",
      "cf-access-jwt-assertion": "signed",
    },
    "work"
  );
  expect(auth.headers.Cookie).toBe("session-id=test; csrftoken=testcsrf");
  expect(auth.headers["X-CSRFToken"]).toBe("testcsrf");
  expect(auth.headers.Origin).toBe("https://plane.example");
  expect(auth.headers["Cf-Access-Jwt-Assertion"]).toBe("signed");
});
test("an idle socket closes at deadline even during stalled verification", async () => {
  vi.useFakeTimers();
  vi.setSystemTime(0);
  const close = vi.fn();
  const check = vi.fn(() => new Promise<number>(() => {}));
  watchAccess(90, check, close);
  await vi.advanceTimersByTimeAsync(60000);
  expect(check).toHaveBeenCalled();

  expect(close).toHaveBeenCalledOnce();
});

test("idle revocation on verification failure and early Plane deadline", async () => {
  vi.useFakeTimers();
  vi.setSystemTime(0);
  const close = vi.fn();
  const check = vi.fn(async () => {
    throw new Error("API unavailable");
  });
  watchAccess(4, check, close);
  watchAccess(200, check, close);
  await vi.advanceTimersByTimeAsync(4000);
  expect(close).toHaveBeenCalledOnce();
  expect(check).not.toHaveBeenCalled();
  await vi.advanceTimersByTimeAsync(51000);
  expect(close).toHaveBeenCalledTimes(2);
  expect(check).toHaveBeenCalledOnce();
});

const page = "11111111-1111-4111-8111-111111111111";
const project = "22222222-2222-4222-8222-222222222222";
const headers = (id: string) => ({
  origin: "https://plane.example",
  cookie: "session-id=" + id + "; csrftoken=testcsrf",
  "cf-access-jwt-assertion": "signed-" + id,
});

test.each(["stale draft", "revocation", "conversion denied", "atomic edit", "locked", "archived"])(
  "two providers: %s",
  async (scenario) => {
    const saved: { user: string; payload: string }[] = [];
    const loads: string[] = [];
    let revoke = false;
    let patchCount = 0;
    const api = createServer(async (req, res) => {
      const user = req.headers.cookie?.split(";")[0]?.split("=")[1] ?? "";
      if (
        req.headers["cf-access-jwt-assertion"] !== "signed-" + user ||
        req.headers.origin !== headers(user).origin ||
        req.headers["x-csrftoken"] !== "testcsrf"
      ) {
        res.writeHead(401).end();
        return;
      }
      res.setHeader("Content-Type", "application/json");
      if (req.url === "/api/users/me/") return res.end(JSON.stringify({ id: user }));
      if (req.url?.includes("live-access/"))
        return res.end(
          JSON.stringify({
            user_id: user,
            project_id: project,
            read_only: revoke && user === "A",
            effective_until: Math.floor(Date.now() / 1000) + 300,
          })
        );
      if (req.method === "PATCH") {
        patchCount++;
        let payload = "";
        for await (const chunk of req) payload += chunk;
        if (scenario === "conversion denied" || !req.url?.endsWith("description/")) return res.writeHead(403).end();
        saved.push({ user, payload });
        return res.end("{}");
      }
      if (req.url?.endsWith("description/")) {
        loads.push(user);
        res.setHeader("Content-Type", "application/octet-stream");
        return res.end();
      }
      return res.end(
        JSON.stringify({
          name: "Title",
          description_html: "<p>body</p>",
          is_locked: scenario === "locked",
          archived_at: scenario === "archived" ? "2026-12-01" : null,
        })
      );
    });
    api.listen(0, "127.0.0.1");
    await once(api, "listening");
    env.API_BASE_URL = "http://127.0.0.1:" + (api.address() as AddressInfo).port;
    const server = new Hocuspocus({
      onAuthenticate,
      beforeHandleMessage: beforeCompanyMessage,
      extensions: [new Database()],
      debounce: 20,
    });
    const socket = new WebSocketServer({ host: "127.0.0.1", port: 0 });
    await once(socket, "listening");
    let count = 0;
    let closed = false;
    socket.on("connection", (ws, req) => {
      const id = count++ === 0 ? "A" : "B";
      Object.assign(req.headers, headers(id));
      req.url = "/?workspaceSlug=work&documentType=project_page";
      server.handleConnection(ws, req, {
        bindSocket: (watch: (close: () => void) => () => void) =>
          ws.once(
            "close",
            watch(() => ws.terminate())
          ),
      });
      if (id === "A")
        ws.once("close", () => {
          closed = true;
        });
    });
    const failed = vi.fn();
    const connect = () =>
      new HocuspocusProvider({
        name: page,
        url: "ws://127.0.0.1:" + (socket.address() as AddressInfo).port,
        onAuthenticationFailed: failed,
        token: JSON.stringify({
          expectedUserId: scenario === "stale draft" ? "B" : undefined,
          id: "attacker",
          cookie: "spoof",
        }),
      });
    const a = connect();
    let b: HocuspocusProvider | undefined;
    try {
      if (scenario === "stale draft") {
        await vi.waitFor(() => expect(failed).toHaveBeenCalled());
        expect(loads).toEqual([]);
        return;
      }
      if (scenario === "conversion denied") {
        await vi.waitFor(() => expect(closed).toBe(true), { timeout: 2000 });
        expect(a.isSynced).toBe(false);
        expect(server.documents.has(page)).toBe(false);
        return;
      }
      await vi.waitFor(() => expect(a.isSynced).toBe(true), { timeout: 4000 });
      b = connect();
      await vi.waitFor(() => expect(b?.isSynced).toBe(true), { timeout: 4000 });
      expect(loads).toEqual(["A"]);
      if (scenario === "locked" || scenario === "archived") {
        expect(a.document.getXmlFragment("default").toJSON()).toContain("body");
        expect(b.document.getXmlFragment("title").toJSON()).toContain("Title");
        expect(patchCount).toBe(0);
        expect(closed).toBe(false);
        return;
      }
      expect(saved[0]?.user).toBe("A");
      if (scenario === "atomic edit") {
        const text = (field: string) => (a.document.getXmlFragment(field).get(0) as Y.XmlElement).get(0) as Y.XmlText;
        a.document.transact(() => {
          text("title").insert(0, "A-");
          text("default").insert(0, "A-");
        });
        await vi.waitFor(() => expect(b?.document.getXmlFragment("default").toJSON()).toContain("A-body"));
        expect(JSON.parse(saved[1].payload)).toMatchObject({
          name: "A-Title",
          description_html: expect.stringContaining("A-body"),
        });
        b.document.getText("extra").insert(0, "accepted");
        await vi.waitFor(() => expect(saved.at(-1)?.user).toBe("B"));
        expect(saved).toHaveLength(3);
        expect(saved[2].payload).toContain("A-body");
        expect(closed).toBe(false);
        return;
      }
      revoke = true;
      a.document.getText("extra").insert(0, "rejected");
      await vi.waitFor(() => expect(closed).toBe(true));
      a.destroy();
      b.document.getText("extra").insert(0, "accepted");
      await vi.waitFor(() => expect(saved.at(-1)?.user).toBe("B"));
      expect(server.documents.get(page)?.getText("extra").toString()).toBe("accepted");
      expect(saved).toHaveLength(2);
    } finally {
      a.destroy();
      b?.destroy();
      for (const ws of socket.clients) ws.terminate();
      socket.close();
      api.close();
    }
  },
  15000
);

test("private PDF image uses only the exporter API credentials and stops at redirect", async () => {
  const image = await sharp({ create: { width: 2, height: 2, channels: 3, background: "#f00" } })
    .png()
    .toBuffer();
  const paths: string[] = [];
  const api = createServer((req, res) => {
    paths.push(req.url ?? "");
    if (req.headers["cf-access-jwt-assertion"] !== "signed-A" || req.headers.cookie !== headers("A").cookie)
      return res.writeHead(401).end();
    if (req.url?.endsWith(page + "/")) return res.writeHead(302, { Location: "/forbidden" }).end();
    res.writeHead(200, { "Content-Type": "image/png" }).end(image);
  });
  api.listen(0, "127.0.0.1");
  await once(api, "listening");
  try {
    env.API_BASE_URL = "http://127.0.0.1:" + (api.address() as AddressInfo).port;
    const service = new ProjectPageService({
      workspaceSlug: "work",
      projectId: project,
      cookie: null,
      auth: connectionAuth(headers("A"), "work"),
    });
    const images = await Effect.runPromise(
      Effect.provide(
        Effect.flatMap(PdfExportService, (pdf) => pdf.processImages(service, "work", project, [project, page], "test")),
        PdfExportService.Default
      )
    );
    expect(images[project]).toMatch(/^data:image\/jpeg/);
    expect(images[page]).toBeUndefined();
    expect(paths.every((url) => url.startsWith("/api/assets/v2/workspaces/work/projects/" + project + "/"))).toBe(true);
  } finally {
    api.close();
  }
});
