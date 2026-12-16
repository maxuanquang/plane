/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export type TreeNode = { id: string; visible_parent_id: string | null };
export type TreeRow = TreeNode & { level: number; children: number; last: boolean };

export function buildTree(nodes: TreeNode[]) {
  const parents = new Map(nodes.map(({ id, visible_parent_id }) => [id, visible_parent_id]));
  const visited = new Set<string>();
  let cycle = false;
  // Walk parent pointers once. Detach one deterministic edge of each legacy cycle in memory.
  for (const start of parents.keys()) {
    if (visited.has(start)) continue;
    let id: string | null = start;
    const path = new Set<string>();
    while (id && parents.has(id) && !visited.has(id)) {
      if (path.has(id)) {
        cycle = true;
        let root = id;
        let current = parents.get(id);
        while (current && current !== id) {
          if (current < root) root = current;
          current = parents.get(current);
        }
        parents.set(root, null);
        break;
      }
      path.add(id);
      id = parents.get(id) ?? null;
    }
    for (const value of path) visited.add(value);
  }
  const children = new Map<string | null, string[]>();
  for (const [id, parent] of parents) {
    const key = parent && parents.has(parent) ? parent : null;
    if (!children.has(key)) children.set(key, []);
    children.get(key)?.push(id);
  }
  const stack: TreeRow[] = [];
  const rows: TreeRow[] = [];
  let height = 0;
  function pushChildren(parent: string | null, level: number) {
    const group = children.get(parent) ?? [];
    for (let i = group.length - 1; i >= 0; i--) {
      const id = group[i];
      stack.push({
        id,
        visible_parent_id: parent,
        level,
        children: children.get(id)?.length ?? 0,
        last: i === group.length - 1,
      });
    }
  }
  pushChildren(null, 1);
  while (stack.length) {
    const row = stack.pop();
    if (!row) break;
    rows.push(row);
    height = Math.max(height, row.level);
    if (row.children) pushChildren(row.id, row.level + 1);
  }
  return { height, rows, cycle };
}

export function visibleRows(rows: TreeRow[], depth: number, overrides: ReadonlyMap<string, boolean>) {
  let hiddenBelow = Infinity;
  const result: TreeRow[] = [];
  for (const row of rows) {
    if (row.level > hiddenBelow) continue;
    result.push(row);
    hiddenBelow = (overrides.get(row.id) ?? row.level < depth) ? Infinity : row.level;
  }
  return result;
}

export function visibleSelection(rows: TreeRow[], selection: ReadonlySet<string>) {
  return rows.filter((row) => selection.has(row.id)).map((row) => row.id);
}
