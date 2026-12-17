/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import assert from "node:assert/strict";
import test from "node:test";
import { create, isCancel } from "axios";
import { createSessionAdapter } from "./adapter.ts";
import { displayNamePatch } from "./profile.ts";
import { canApply, decideSession, Session } from "./session.ts";

const active = { state: "active", redirect_to: "/demo" };
const expired = () => Response.json({ code: "SESSION_EXPIRED" }, { status: 401 });
const missing = () => Response.json({ code: "NO_SESSION" }, { status: 401 });

function device() {
  let marker: string | null = null;
  function tab(...responses: (Response | Promise<Response>)[]) {
    const calls: string[] = [];
    let tokens = 0;
    const session = new Session({
      read: () => marker,
      write: (value) => {
        marker = value;
      },
      request: async (url, options) => {
        if (url.includes("csrf-token")) return Response.json({ csrf_token: String(++tokens) });
        if (options.body) assert.equal(new Headers(options.headers).get("X-CSRFToken"), String(tokens));
        calls.push(options.body ? (JSON.parse(String(options.body)).intent ?? "logout") : "GET");
        return responses.shift()!;
      },
    });
    return { session, calls, responses };
  }
  return tab;
}

test("late results and writes stay blocked", () => {
  assert.equal(canApply(1, 2), false);
  assert.equal(decideSession({ code: "NO_SESSION", seen: true, method: "GET", retried: false }), "prompt");
  assert.equal(decideSession({ code: "SESSION_EXPIRED", seen: true, method: "POST", retried: false }), "stop");
});
test("parallel bootstrap opens once and refreshes CSRF, lost cookie after reload prompts", async () => {
  const tab = device();
  const { session, calls } = tab(missing(), Response.json(active));
  await Promise.all([session.check(), session.check()]);
  assert.deepEqual(calls, ["GET", "initial"]);
  assert.equal(session.ticket().csrf, "2");
  const next = tab(missing());
  await next.session.check();
  assert.equal(next.session.status, "prompt");
  assert.deepEqual(next.calls, ["GET"]);
});
test("parallel reads resume once, late 401 shares that result, repeated 401 locks", async () => {
  const { session, calls } = device()(Response.json(active), Response.json(active));
  await session.check();
  const ticket = session.ticket();
  await Promise.all([session.expired(ticket, "GET", false), session.expired(ticket, "GET", false)]);
  await session.expired(ticket, "GET", false);
  await assert.rejects(session.expired(session.ticket(), "GET", true));
  assert.deepEqual(calls, ["GET", "resume"]);
  assert.equal(session.status, "prompt");
});
test("write expiry never resumes", async () => {
  const { session, calls } = device()(Response.json(active));
  await session.check();
  await assert.rejects(session.expired(session.ticket(), "POST", false));
  assert.deepEqual(calls, ["GET"]);
});
for (const [name, responses] of [
  ["HTML", [new Response("<html>")]],
  ["repeated expiry", [expired(), expired()]],
] as const) {
  test(name + " fails closed", async () => {
    const { session, calls } = device()(...responses);
    await session.check();
    assert.equal(session.status, "prompt");
    assert.ok(calls.length <= 2);
  });
}
test("offline tab rejects late results even before storage event and cannot reopen on online", async () => {
  const tab = device();
  const a = tab(Response.json(active));
  await a.session.check();
  const ticket = a.session.ticket();
  const b = tab(Response.json(active), new Response(null, { status: 204 }), Response.json(active));
  await b.session.check();
  await b.session.logout();
  await b.session.login();
  assert.throws(() => a.session.verify(ticket));
  assert.ok(ticket.signal.aborted);
  await a.session.check();
  assert.deepEqual(a.calls, ["GET"]);
  assert.equal(a.session.status, "prompt");
});
test("failed logout persists a local lock until retry succeeds", async () => {
  const tab = device();
  const { session } = tab(Response.json(active), new Response("<html>"));
  await session.check();
  const ticket = session.ticket();
  await session.logout();
  assert.throws(() => session.verify(ticket));
  const reload = tab(new Response(null, { status: 204 }));
  await reload.session.check();
  assert.equal(reload.session.status, "pending");
  await reload.session.logout();
  assert.equal(reload.session.status, "out");
  assert.deepEqual(reload.calls, ["logout"]);
});

test("a late session read cannot publish after a reset", async () => {
  const { session, calls } = device()(Response.json(active));
  const pending = session.check();
  session.resetSession();
  await pending;
  assert.equal(session.destination, undefined);
  assert.equal(session.status, "prompt");
  assert.deepEqual(calls, ["GET"]);
});

test("on reconnect missing cookies block queued requests and never open a new account", async () => {
  const { session, calls } = device()(Response.json(active), missing());
  await session.check();
  const ticket = session.ticket();
  const check = session.check();
  await assert.rejects(session.whenChecked());
  await check;
  assert.throws(() => session.verify(ticket));
  assert.deepEqual(calls, ["GET", "GET"]);
});

test("tab-local prompt does not lock a newer session in another tab", async () => {
  const tab = device();
  const a = tab(Response.json(active));
  await a.session.check();
  tab().session.lockTab();
  assert.ok(a.session.ticket());
});

test("Axios adapter handles validateStatus:null, retries GET once, never resends a mutation", async () => {
  const { session, calls } = device()(Response.json(active), Response.json(active));
  await session.check();
  const methods: string[] = [];
  const client = create({
    validateStatus: null,
    adapter: createSessionAdapter(session, "https://example.test", async (config) => {
      methods.push(config.method!);
      if (config.method === "patch") assert.equal(config.headers.get("X-CSRFToken"), "3");
      return {
        config,
        status: methods.length === 2 ? 200 : 401,
        statusText: "",
        headers: {},
        data: methods.length === 2 ? JSON.stringify({ id: crypto.randomUUID() }) : '{"code":"SESSION_EXPIRED"}',
      };
    }),
  });
  await client.get("/api/users/me/");
  await assert.rejects(client.patch("/api/user/", {}));
  assert.deepEqual(methods, ["get", "get", "patch"]);
  assert.deepEqual(calls, ["GET", "resume"]);
});

test("Axios adapter drops an already dispatched response on logout", async () => {
  const { session } = device()(Response.json(active), new Response(null, { status: 204 }));
  await session.check();
  const client = create({
    adapter: createSessionAdapter(session, "https://example.test", async (config) => {
      await session.logout();
      return { config, status: 200, statusText: "", headers: {}, data: "private" };
    }),
  });
  await assert.rejects(client.get("/api/users/me/"), isCancel);
  assert.equal(session.status, "out");
});

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

for (const verified of [true, false]) {
  test(
    "a pre-focus response waits for revalidation and " +
      (verified ? "applies after success" : "is discarded on missing cookie"),
    async () => {
      const recheck = deferred<Response>();
      const { session, calls } = device()(Response.json(active), recheck.promise);
      await session.check();
      const dispatched = deferred<void>();
      const release = deferred<void>();
      const client = create({
        adapter: createSessionAdapter(session, "https://example.test", async (config) => {
          dispatched.resolve();
          await release.promise;
          return { config, status: 200, statusText: "", headers: {}, data: "private" };
        }),
      });
      let applied: boolean | undefined;
      const request = client.get("/api/profile/").then(
        () => {
          applied = true;
          return true;
        },
        () => {
          applied = false;
          return false;
        }
      );
      await dispatched.promise;
      const check = session.check();
      release.resolve();
      await new Promise((resolve) => setTimeout(resolve, 0));
      assert.equal(applied, undefined);
      assert.equal(session.verifying, true);
      recheck.resolve(verified ? Response.json(active) : missing());
      await Promise.all([check, request]);
      assert.equal(applied, verified);
      assert.equal(session.verifying, false);
      assert.equal(session.status, verified ? "ready" : "prompt");
      assert.deepEqual(calls, ["GET", "GET"]);
    }
  );
}

for (const [status, data] of [
  [403, { code: "ACCESS_DENIED" }],
  [503, { id: "11111111-1111-4111-8111-111111111111" }],
  [200, { id: "bad" }],
  [200, {}],
] as const) {
  test("current user rejects " + status + " " + JSON.stringify(data) + " despite validateStatus:null", async () => {
    const { session } = device()(Response.json(active));
    await session.check();
    const client = create({
      validateStatus: null,
      adapter: createSessionAdapter(session, "https://example.test", async (config) => ({
        config,
        status,
        statusText: "",
        headers: {},
        data: JSON.stringify(data),
      })),
    });
    await assert.rejects(client.get("/api/users/me/"));
  });
}

for (const [method, status, data, allowed] of [
  ["POST", 204, "", true],
  ["DELETE", 204, null, true],
  ["POST", 204, "<html>", false],
  ["POST", 200, "<html>", false],
  ["GET", 200, "", false],
] as const) {
  test(`Django HTML header on ${method} ${status} with ${data ? "body" : "no body"}`, async () => {
    const { session } = device()(Response.json(active));
    await session.check();
    const client = create({
      adapter: createSessionAdapter(session, "https://example.test", async (config) => ({
        config,
        status,
        statusText: "",
        headers: { "content-type": "text/html; charset=utf-8" },
        data,
      })),
    });
    const request = client.request({ method, url: "/api/company-sso/v1/invitations/a/accept/" });
    if (allowed) {
      assert.equal((await request).status, 204);
      assert.equal(session.status, "ready");
    } else {
      await assert.rejects(request);
      assert.notEqual(session.status, "ready");
    }
  });
}

test("multipart uploads keep the file and receive CSRF only on the local API", async () => {
  const { session } = device()(Response.json(active));
  await session.check();
  const form = new FormData();
  form.append("file", new File(["png"], "example.png"));
  const client = create({
    withCredentials: false,
    adapter: createSessionAdapter(session, "https://example.test", async (config) => {
      assert.equal(config.data, form);
      assert.equal(config.headers.has("X-CSRFToken"), config.url?.startsWith("/api/"));
      return { config, status: 204, statusText: "", headers: {}, data: "" };
    }),
  });
  await client.postForm("/api/company-sso/v1/assets/example/", form);
  await client.postForm("https://storage.example.test/uploads/", form);
});

test("editor waits for revalidation and discards grants issued before a new check", async () => {
  const check = deferred<Response>();
  const grant = deferred<Response>();
  const { session, calls } = device()(Response.json(active), check.promise, grant.promise, Response.json(active));
  await session.check();
  const initial = session.editorSignal;
  const checking = session.check();
  assert.ok(initial.aborted);
  const signal = session.editorSignal;
  const access = session.verifyPage(signal, "a", "demo", "project", "page");
  await Promise.resolve();
  assert.equal(calls.length, 2);
  check.resolve(Response.json(active));
  await checking;
  await Promise.resolve();
  await Promise.resolve();
  assert.equal(calls.length, 3);
  await session.check();
  grant.resolve(
    Response.json({
      user_id: "a",
      project_id: "project",
      read_only: false,
      effective_until: Math.floor(Date.now() / 1000) + 100,
    })
  );
  assert.equal(await access, false);
});

test("a page grant for another account locks the old tab", async () => {
  const { session } = device()(
    Response.json(active),
    Response.json({
      user_id: "b",
      project_id: "project",
      read_only: false,
      effective_until: Math.floor(Date.now() / 1000) + 100,
    })
  );
  await session.check();
  const signal = session.editorSignal;
  assert.equal(await session.verifyPage(signal, "a", "demo", "project", "page"), false);
  assert.equal(signal.aborted, true);
  assert.equal(session.status, "prompt");
});

test("profile updates send only the display name", () => {
  const form = { display_name: "Mai", first_name: "Ignored", email: "example@corp.example", avatar_url: "private" };
  assert.deepEqual(displayNamePatch(form), { display_name: "Mai" });
});
test("link conflicts survive initial and interactive resets but clear after login", async () => {
  const request_id = crypto.randomUUID();
  const conflict = () =>
    Response.json({ code: "LINK_REQUIRED", request_id, email: "private@corp.example" }, { status: 409 });
  const { session } = device()(missing(), conflict(), conflict(), Response.json(active));
  await session.check();
  assert.equal(session.status, "prompt");
  assert.deepEqual(session.failure, { code: "LINK_REQUIRED", request_id });
  await session.login();
  assert.deepEqual(session.failure, { code: "LINK_REQUIRED", request_id });
  await session.login();
  assert.equal(session.failure, undefined);
});

test("a session read never carries arbitrary strings into the prompt", async () => {
  const { session } = device()(
    Response.json({ code: "private@corp.example", request_id: "<unsafe>" }, { status: 409 })
  );
  await session.check();
  assert.equal(session.status, "prompt");
  assert.equal(session.failure, undefined);
});

for (const operation of ["GET", "resume"]) {
  test(operation + " retains only safe server error details", async () => {
    const details = { code: "LINK_REQUIRED", request_id: crypto.randomUUID() };
    const prefix = operation === "resume" ? [expired()] : [];
    const { session } = device()(...prefix, Response.json(details, { status: 409 }));
    await session.check();
    assert.deepEqual(session.failure, details);
  });
}

test("a link conflict on a normal request locks the session and keeps its reference", async () => {
  const { session } = device()(Response.json(active));
  await session.check();
  const data = { code: "LINK_REQUIRED", request_id: crypto.randomUUID() };
  const client = create({
    adapter: createSessionAdapter(session, "https://example.test", async (config) => ({
      config,
      status: 409,
      statusText: "",
      headers: {},
      data,
    })),
  });
  await assert.rejects(client.get("/api/users/me/"));
  assert.equal(session.status, "prompt");
  assert.deepEqual(session.failure, data);
});

test("an unlinked invitation recipient does not lock the sender's session", async () => {
  const { session } = device()(Response.json(active));
  await session.check();
  const data = { code: "LINK_REQUIRED", request_id: crypto.randomUUID() };
  const client = create({
    adapter: createSessionAdapter(session, "https://example.test", async (config) => ({
      config,
      status: 409,
      statusText: "",
      headers: {},
      data,
    })),
  });
  const result = await client.post("/api/company-sso/v1/workspaces/team/invitations/", {});
  assert.deepEqual(result.data, data);
  assert.equal(session.status, "ready");
  assert.equal(session.failure, undefined);
});
