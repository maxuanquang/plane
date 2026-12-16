/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { selectedType } from "./catalog.ts";

test("only explicit choices for the active workspace override the server default", () => {
  assert.equal(selectedType("a", undefined), undefined);
  assert.equal(selectedType("a", { workspace: "a", id: "goal" }), "goal");
  assert.equal(selectedType("b", { workspace: "a", id: "goal" }), undefined);
});
