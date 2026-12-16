/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useContext, useState, useEffect, useMemo, useCallback, useRef } from "react";
import { StoreContext } from "@/lib/store-context";
import { isAxiosError } from "axios";
import type { TIssue } from "@plane/types";
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { workItemAPI } from "../../work-item-types/picker";
import { buildTree } from "./tree";
import type { TreeNode } from "./tree";

type RowData = TIssue & TreeNode & { visible_children_count: number };
type Projection = ReturnType<typeof buildTree>;

// The parent projection only belongs to this query. Never overwrite a real parent with a filtered one.
export function useTreeSource(path: string, query: string) {
  const { peekIssue } = useIssueDetail();
  const issue = useContext(StoreContext)!.issue.issues;
  const ready = useRef<AbortSignal | undefined>(undefined);
  const [tree, setTree] = useState<Projection>();
  const [loaded, setLoaded] = useState<Set<string>>(new Set());
  const [error, setError] = useState(false);
  const [saving, setSaving] = useState(false);
  const [revision, setRevision] = useState(0);
  const [created, setCreated] = useState<string>();
  const reveal = useRef<string | undefined>(undefined);
  const retried = useRef(false);
  const controller = useRef<AbortController | null>(null);
  const params = useMemo(() => JSON.parse(query), [query]);
  const refresh = useCallback((retry = false) => {
    controller.current?.abort();
    retried.current = retry;
    setRevision((r) => r + 1);
  }, []);
  const fail = useCallback((e: unknown) => {
    if (isAxiosError(e) && [401, 403, 404].includes(e.response?.status ?? 0)) {
      setTree(undefined);
      setLoaded(new Set());
    }
    setError(true);
  }, []);
  const previousPeek = useRef(peekIssue?.issueId);
  useEffect(() => {
    if (previousPeek.current && previousPeek.current !== peekIssue?.issueId) refresh();
    previousPeek.current = peekIssue?.issueId;
  }, [peekIssue?.issueId, refresh]);
  useEffect(() => {
    const changed = (e: Event) => {
      const item = (e as CustomEvent<TIssue>).detail;
      if (item && !path.includes("/projects/" + item.project_id + "/")) return;
      if (item) reveal.current = item.id;
      refresh();
    };
    window.addEventListener("focus", changed);
    window.addEventListener("plane:work-item-created", changed);
    return () => {
      window.removeEventListener("focus", changed);
      window.removeEventListener("plane:work-item-created", changed);
    };
  }, [path, refresh]);
  useEffect(() => {
    const request = new AbortController();
    controller.current = request;
    const { signal } = request;
    setError(false);
    workItemAPI
      .get(path, { params, signal })
      .then(({ data }: { data: { nodes: TreeNode[] } }) => {
        if (signal.aborted) return;
        ready.current = signal;
        setTree(buildTree(data.nodes));
        setLoaded(new Set());
        setCreated(reveal.current);
        reveal.current = undefined;
        return data;
      })
      .catch((e) => {
        if (!signal.aborted) fail(e);
      });
    return () => request.abort();
  }, [path, params, revision, fail]);

  const positions = useMemo(() => new Map(tree?.rows.map((row) => [row.id, row])), [tree]);
  const [range, setRange] = useState("");
  useEffect(() => {
    const ids = range
      .split(",")
      .filter((id) => id && !loaded.has(id))
      .slice(0, 100);
    const epoch = controller.current?.signal;
    if (!tree || !ids.length || !epoch || ready.current !== epoch || epoch.aborted || error) return;
    const batch = new AbortController();
    const { signal } = batch;
    workItemAPI
      .post(path + "rows/", { ids }, { params, signal })
      .then(({ data }: { data: { items: RowData[] } }) => {
        if (signal.aborted || epoch.aborted) return;
        if (
          data.items.length !== ids.length ||
          data.items.some((row) => {
            const node = positions.get(row.id);
            return (
              !node ||
              (!tree.cycle &&
                (node.visible_parent_id !== row.visible_parent_id || node.children !== row.visible_children_count))
            );
          })
        ) {
          if (retried.current) setError(true);
          else refresh(true);
          return;
        }
        issue.addIssue(
          data.items.map(({ visible_parent_id: _parent, visible_children_count: _count, ...item }) => item as TIssue)
        );
        setLoaded((prev) => new Set([...prev, ...ids]));
        return data;
      })
      .catch((e) => {
        if (!epoch.aborted && !signal.aborted) fail(e);
      });
    return () => batch.abort();
  }, [error, tree, range, params, path, loaded, issue, positions, fail, refresh]);
  async function assign(ids: string[], typeId: string) {
    if (!ids.length || saving) return;
    setSaving(true);
    controller.current?.abort();
    try {
      await workItemAPI.post(path + "type/", { ids, type_id: typeId });
      refresh();
    } catch (e) {
      fail(e);
    } finally {
      setSaving(false);
    }
  }
  return { tree, loaded, error, refresh, assign, saving, setRange, created, positions, fail };
}
