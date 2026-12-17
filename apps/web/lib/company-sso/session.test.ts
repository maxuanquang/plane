/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import assert from "node:assert/strict";
import test from "node:test";
import { bootstrapSession, loginPath, pageFor, invitationResult, sameUser } from "./session.ts";

const endpoint = "/api/company-sso/v1/session/";

test("only initial 404 leaves CE login intact", async () => {
  assert.equal(await bootstrapSession("", async () => new Response(null, { status: 404 })), "off");
  await Promise.all(
    [403, 500, 502].map(async (status) => {
      await assert.rejects(bootstrapSession("", async () => new Response(null, { status })));
    })
  );
  await assert.rejects(bootstrapSession("", async () => Response.json({ status: "other" })));
});

test("an existing session is read without performing a write", async () => {
  const state = await bootstrapSession("", async (url, init) => {
    assert.equal(url, endpoint);
    assert.equal(init?.method ?? "GET", "GET");
    return Response.json({ status: "active" });
  });
  assert.equal(state, "active");
});

test("401 opens a session with a fresh CSRF token, no referrer and no redirects", async () => {
  const steps = [endpoint, "/auth/get-csrf-token/", endpoint];
  const state = await bootstrapSession("", async (url, init) => {
    assert.equal(url, steps.shift());
    assert.equal(init?.credentials, "include");
    assert.equal(init?.referrerPolicy, "no-referrer");
    assert.equal(init?.redirect, "error");
    if (steps.length === 2) return new Response(null, { status: 401 });
    if (steps.length === 1) return Response.json({ csrf_token: "fresh" });
    assert.equal(init?.method, "POST");
    assert.equal(new Headers(init.headers).get("X-CSRFToken"), "fresh");
    return Response.json({ status: "waiting" });
  });
  assert.equal(state, "waiting");
  assert.deepEqual(steps, []);
});

test("a failed session POST is never retried or mistaken for off mode", async () => {
  await Promise.all(
    [401, 403, 404, 503].map(async (status) => {
      const codes = [401, 200, status];
      await assert.rejects(
        bootstrapSession("", async () => Response.json({ csrf_token: "fresh" }, { status: codes.shift() }))
      );
      assert.deepEqual(codes, []);
    })
  );
});

test("waiting can open both CE invitation pages but no onboarding or workspace", () => {
  for (const path of ["/", "/onboarding", "/create-workspace", "/my-team/projects"]) {
    assert.equal(pageFor("waiting", path, ""), "waiting");
  }
  assert.equal(pageFor("waiting", "/invitations", ""), "render");
  assert.equal(pageFor("waiting", "/workspace-invitations/", "?token=abc"), "render");
  assert.equal(pageFor("active", "/workspace-invitations/", ""), "reopen");
  assert.equal(pageFor("active", "/sign-up", "?next_path=//example.org"), "home");
  assert.equal(pageFor("active", "/accounts/set-password", ""), "home");
  assert.equal(pageFor("active", "/my-team/projects", ""), "render");
  assert.equal(pageFor("off", "/onboarding", ""), "render");
});

test("required login discards invite tokens and CE continues to preserve its own next_path", () => {
  const pathname = "/workspace-invitations/";
  assert.equal(loginPath(true, pathname, "?slug=foo&token=secret"), pathname);
  assert.equal(loginPath(true, "/one", "?next_path=//other&token=secret"), "/");
  assert.equal(loginPath(false, pathname, "?token=abc"), "/?next_path=%2Fworkspace-invitations%2F%3Ftoken%3Dabc");
  assert.equal(loginPath(false, "/", ""), null);
});

test("accept reloads the chosen workspace, decline returns to the session screen", () => {
  assert.equal(invitationResult(true, "alpha-1"), "/alpha-1");
  assert.equal(invitationResult(false, "alpha-1"), "/");
  assert.equal(invitationResult(true, "/example.org"), "/");
  assert.equal(invitationResult(true, "foo?token=123"), "/");
});

test("discard the old UI on account switch, expiry or missing identity", async () => {
  assert.equal(await sameUser("", "a", async () => Response.json({ id: "a" })), true);
  assert.equal(await sameUser("", "a", async () => Response.json({ id: "b" })), false);
  assert.equal(await sameUser("", "a", async () => new Response(null, { status: 401 })), false);
  assert.equal(await sameUser("", "a", async () => Response.json({})), false);
});
