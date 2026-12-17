/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { strict as assert } from "node:assert";
import { test } from "node:test";
import {
  acceptBody,
  canManageProjectInvitations,
  invitationAction,
  inboxState,
  invitationDestination,
  invitationsPath,
  invitationError,
  singleFlight,
} from "./invitations.ts";

test("defer and accept are isolated", () => {
  assert.equal(invitationAction("defer", "a", 2), null);
  assert.deepEqual(acceptBody(2), { revision: 2 });
  assert.deepEqual(invitationAction("accept", "a", 2), {
    path: "/api/company-sso/v1/invitations/a/accept/",
    method: "POST",
    body: { revision: 2 },
  });
});

test("only eligible invitations returned by the server are actionable", () => {
  assert.equal(inboxState("waiting", 0), "waiting");
  assert.equal(inboxState("invited", 1), "invited");
  assert.equal(inboxState("active", 1), "invited");
  assert.equal(inboxState("active", 0), "empty");
  // Last project invitation is no longer eligible.
  assert.equal(inboxState("invited", 0), "waiting");
});

test("acceptance selects the chosen workspace or project", () => {
  assert.equal(invitationDestination({ workspace_slug: "login", project_id: null }), "/login/projects");
  assert.equal(invitationDestination({ workspace_slug: "second", project_id: "a" }), "/second/projects/a/issues");
});

test("conflicts require review and eligibility messages disclose no address", () => {
  assert.equal(invitationError(409, "INVITE_CHANGED"), "review");
  assert.equal(invitationError(409, "LINK_REQUIRED"), "first_login");
  assert.equal(invitationError(400, "person@example.com"), "failed");
});

test("a second click cannot post while acceptance is pending", async () => {
  let count = 0;
  const run = singleFlight();
  const post = async () => {
    count++;
  };
  await Promise.all([run(post), run(post)]);
  assert.equal(count, 1);
  await run(post);
  assert.equal(count, 2);
});

test("admin scope paths never post to the recipient list", () => {
  const root = "/api/company-sso/v1/";
  assert.equal(invitationsPath(), root + "invitations/");
  assert.equal(invitationsPath({ workspaceSlug: "one" }), root + "workspaces/one/invitations/");
  assert.equal(
    invitationsPath({ workspaceSlug: "two", projectId: "three" }),
    root + "workspaces/two/projects/three/invitations/"
  );
});

test("SSO invitations require an explicit admin role in the chosen project even for workspace admins", () => {
  const permissions = { first: { one: 15, two: 20, three: 5 }, second: { one: 20 } };
  assert.equal(canManageProjectInvitations(permissions, "first", "one"), false);
  assert.equal(canManageProjectInvitations(permissions, "first", "two"), true);
  assert.equal(canManageProjectInvitations(permissions, "first", "three"), false);
  assert.equal(canManageProjectInvitations(permissions, "second", "one"), true);
  assert.equal(canManageProjectInvitations(permissions, "second", "two"), false);
  assert.equal(canManageProjectInvitations(permissions, "unknown", "one"), false);
});

test("invitation failures retain valid references without revealing server text", async () => {
  const { invitationFailure } = await import("./invitations.ts");
  const request_id = crypto.randomUUID();
  assert.deepEqual(invitationFailure(409, { code: "INVITE_CHANGED", request_id, email: "private" }), {
    message: "review",
    request_id,
  });
  assert.deepEqual(invitationFailure(409, { code: "LINK_REQUIRED", request_id: "bad" }), {
    message: "first_login",
    request_id: undefined,
  });
  assert.deepEqual(invitationFailure(503, { code: "IDENTITY_UNAVAILABLE", request_id }), {
    message: "failed",
    request_id,
  });
});
