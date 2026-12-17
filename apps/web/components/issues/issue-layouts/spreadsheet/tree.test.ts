/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { buildTree, visibleRows, visibleSelection } from "./tree.ts";

const node = (id: number, parent?: number) => ({ id: String(id), visible_parent_id: parent ? String(parent) : null });
test("parents before children, stable sibling order and exact depth counts", () => {
  const tree = buildTree([
    node(3, 2),
    node(14),
    node(2, 14),
    node(4, 2),
    node(11, 4),
    node(12, 11),
    node(13, 4),
    node(5, 2),
    node(1),
    node(1),
  ]);
  assert.equal(tree.height, 5);
  assert.deepEqual(
    [1, 2, 3, 4, 5].map((level) => visibleRows(tree.rows, level, new Map()).length),
    [2, 3, 6, 8, 9]
  );
  const overrides = new Map([
    ["4", false],
    ["11", true],
  ]);
  let rows = visibleRows(tree.rows, 4, overrides);
  assert.deepEqual(
    rows.map((r) => r.id),
    ["14", "2", "3", "4", "5", "1"]
  );
  assert.deepEqual(visibleSelection(rows, new Set(["2", "12"])), ["2"]);
  overrides.set("4", true);
  rows = visibleRows(tree.rows, 4, overrides);
  assert.equal(rows.length, 9);
});
test("cycles without roots and missing parents are visible once", () => {
  const tree = buildTree([node(3, 2), node(2, 3), node(1, 99), node(4, 4)]);
  assert.equal(tree.cycle, true);
  assert.equal(new Set(tree.rows.map((r) => r.id)).size, 4);
  assert.equal(tree.rows.find((r) => r.id === "2")?.level, 1);
});
test("5000 levels do not recurse", () => {
  const tree = buildTree(Array.from({ length: 5000 }, (_, i) => node(5000 - i, 4999 - i)));
  assert.equal(tree.height, 5000);
  assert.equal(visibleRows(tree.rows, 4, new Map()).length, 4);
});
