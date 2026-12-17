/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState, useEffect, useRef, useMemo, useLayoutEffect } from "react";
import type { ComponentProps, ReactNode, KeyboardEvent } from "react";
import { observer } from "mobx-react";
import { SPREADSHEET_PROPERTY_LIST } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { EIssueLayoutTypes } from "@plane/types";
import { SpreadsheetColumnsToggle } from "@/components/issues/spreadsheet-columns-toggle";
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useProject } from "@/hooks/store/use-project";
import useIssuePeekOverviewRedirection from "@/hooks/use-issue-peek-overview-redirection";
import { usePlatformOS } from "@/hooks/use-platform-os";
import { TypePicker, useWorkItemTypes } from "../../work-item-types/picker";
import { QuickAddIssueRoot, SpreadsheetAddIssueButton } from "../quick-add";
import { IssueColumn } from "./issue-column";
import { SpreadsheetHeaderColumn } from "./spreadsheet-header-column";
import type { SpreadsheetView } from "./spreadsheet-view";
import { visibleRows, visibleSelection } from "./tree";
import type { TreeRow } from "./tree";
import { usePublishTreeCount } from "./tree-count";
import { useTreeSource } from "./use-tree-source";

type Props = Pick<
  ComponentProps<typeof SpreadsheetView>,
  | "displayProperties"
  | "displayFilters"
  | "handleDisplayFilterUpdate"
  | "handleDisplayPropertiesUpdate"
  | "updateIssue"
  | "quickAddCallback"
> & {
  slug: string;
  projectId: string;
  query: string;
  preference: string;
  toggle: ReactNode;
  editable: boolean;
};
const button = "shrink-0 rounded px-2 py-1 hover:bg-layer-2 disabled:opacity-40";
const empty: TreeRow[] = [];
const step = 22;
const rowHeight = 44;

function Guides({ row, positions }: { row: TreeRow; positions: Map<string, TreeRow> }) {
  const lines: ReactNode[] = [];
  let node: TreeRow | undefined = row;
  while (node?.visible_parent_id) {
    const here = node === row;
    if (here || !node.last)
      lines.push(
        <span
          key={node.id}
          className="absolute top-0 border-l border-subtle"
          style={{ left: (node.level - 2) * step + 9, height: here && node.last ? "50%" : "100%" }}
        />
      );
    node = positions.get(node.visible_parent_id);
  }
  return (
    <span aria-hidden="true" className="relative h-full shrink-0" style={{ width: (row.level - 1) * step }}>
      {lines}
      {row.level > 1 && <span className="absolute top-1/2 right-0 w-[13px] border-t border-subtle" />}
    </span>
  );
}

export const TreeView = observer(function TreeView(props: Props) {
  const {
    slug,
    projectId,
    query,
    preference,
    toggle,
    editable,
    displayProperties,
    displayFilters,
    handleDisplayFilterUpdate,
    handleDisplayPropertiesUpdate,
    quickAddCallback,
    updateIssue,
  } = props;
  const { t } = useTranslation();
  const { currentProjectDetails, getProjectIdentifierById } = useProject();
  const { issue } = useIssueDetail();
  const { handleRedirection } = useIssuePeekOverviewRedirection();
  const { isMobile } = usePlatformOS();
  const catalog = useWorkItemTypes(slug);
  const source = useTreeSource(`/api/workspaces/${slug}/projects/${projectId}/issues/tree/`, query);
  const { tree, positions, setRange, created, loaded, assign, refresh, saving } = source;
  const columns = SPREADSHEET_PROPERTY_LIST.filter(
    (c) =>
      (c !== "cycle" || currentProjectDetails?.cycle_view) && (c !== "modules" || currentProjectDetails?.module_view)
  );
  const isEstimateEnabled = currentProjectDetails?.estimate !== null;
  const rows = tree?.rows ?? empty;
  usePublishTreeCount(rows.length);
  const height = tree?.height ?? 0;
  const [depth, setDepth] = useState(() => Number(localStorage.getItem(preference + ":level")) || 4);
  const [branches, setBranches] = useState(new Map<string, boolean>());
  const [selected, setSelected] = useState(new Set<string>());
  const anchor = useRef<string | undefined>(undefined);
  const scroller = useRef<HTMLDivElement>(null);
  const [top, setTop] = useState(0);
  const [size, setSize] = useState(800);
  const [focus, setFocus] = useState<{ id: string; column: number }>();
  const visible = useMemo(() => visibleRows(rows, depth, branches), [rows, depth, branches]);
  const selectedIds = useMemo(() => visibleSelection(visible, selected), [visible, selected]);
  const level = visible.reduce((l, r) => Math.max(l, r.level), 0);
  const all = visible.length === rows.length;
  const start = Math.max(0, Math.min(visible.length - Math.ceil(size / rowHeight), Math.floor(top / rowHeight)) - 6);
  const end = Math.min(visible.length, start + Math.ceil(size / rowHeight) + 14);
  const chunk = visible.slice(start, end);
  const range = chunk.map((x) => x.id).join(",");
  useEffect(() => setRange(range), [range, setRange]);
  useLayoutEffect(() => {
    const element = scroller.current;
    if (!element) return;
    const resize = new ResizeObserver(() => setSize(element.clientHeight));
    resize.observe(element);
    return () => resize.disconnect();
  }, []);
  useEffect(() => {
    if (selectedIds.length !== selected.size) setSelected(new Set(selectedIds));
    if (!visible.some((r) => r.id === anchor.current)) anchor.current = undefined;
  }, [visible, selectedIds, selected]);
  useEffect(() => {
    if (!created) return;
    let parent = positions.get(created)?.visible_parent_id;
    const changes = new Map<string, boolean>();
    while (parent) {
      changes.set(parent, true);
      parent = positions.get(parent)?.visible_parent_id;
    }
    setBranches((old) => new Map([...old, ...changes]));
    if (positions.has(created)) setFocus({ id: created, column: 0 });
  }, [created, positions]);
  useLayoutEffect(() => {
    if (!focus || !scroller.current) return;
    const index = visible.findIndex((row) => row.id === focus.id);
    if (index < 0) {
      setFocus(undefined);
      return;
    }
    const box = scroller.current;
    if (index * rowHeight < box.scrollTop) box.scrollTop = index * rowHeight;
    else if ((index + 2) * rowHeight > box.scrollTop + box.clientHeight)
      box.scrollTop = (index + 2) * rowHeight - box.clientHeight;
    const row = box.querySelector<HTMLTableRowElement>(`tr[data-id="${focus.id}"]`);
    if (row && loaded.has(focus.id)) {
      const cell = row.cells[focus.column] ?? row.cells[0];
      cell.focus({ preventScroll: true });
      if (focus.column) cell.scrollIntoView({ block: "nearest", inline: "nearest" });
      else {
        const indent = (visible[index].level - 1) * step;
        if (indent + 300 > box.scrollLeft + box.clientWidth || indent < box.scrollLeft) box.scrollLeft = indent;
      }
      setFocus(undefined);
    }
  }, [focus, visible, range, loaded]);
  function move(e: KeyboardEvent<HTMLTableCellElement> | KeyboardEvent<HTMLTableRowElement>, index: number) {
    const cell = e.target;
    if (!(cell instanceof HTMLTableCellElement)) return;
    const column = cell.cellIndex;
    const row = visible[index];
    if (["Enter", " "].includes(e.key)) {
      e.preventDefault();
      cell.querySelector<HTMLElement>(".clickable")?.click();
      return;
    }
    if (!["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
    e.preventDefault();
    const next =
      e.key === "ArrowUp"
        ? index - 1
        : e.key === "ArrowDown"
          ? index + 1
          : e.key === "Home"
            ? 0
            : e.key === "End"
              ? visible.length - 1
              : index;
    const col = column + (e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0);
    if (visible[next] && col >= 0 && col < (cell.parentElement?.children.length ?? 1))
      setFocus({ id: visible[next]?.id ?? row.id, column: col });
  }
  function showDepth(value: number) {
    localStorage.setItem(preference + ":level", String(value));
    setDepth(value);
    setBranches(new Map());
  }
  function select(index: number, shift: boolean) {
    const next = new Set(selectedIds);
    const id = visible[index].id;
    const from = shift ? visible.findIndex((r) => r.id === anchor.current) : -1;
    if (from >= 0) for (const row of visible.slice(Math.min(from, index), Math.max(from, index) + 1)) next.add(row.id);
    else if (next.has(id)) next.delete(id);
    else next.add(id);
    anchor.current = id;
    setSelected(next);
  }
  const canEdit = editable && !saving && !source.error;
  const update: Props["updateIssue"] = async (project, id, data) => {
    try {
      await updateIssue?.(project, id, data);
      refresh();
    } catch (e) {
      // Legacy issue services sometimes discard HTTP status. Revalidate the visible set on failure.
      source.fail(e);
      refresh();
    }
  };
  const width = 450 + Math.max(0, level - 1) * step;
  return (
    <div className="flex size-full min-h-0 flex-col bg-surface-1 text-13 text-primary" data-testid="work-tree">
      <div className="flex shrink-0 flex-wrap items-center gap-1 border-b border-subtle px-page-x py-1.5">
        {toggle}
        <div className="ml-2 flex divide-x divide-subtle rounded border border-subtle">
          <button
            className={button}
            disabled={all}
            aria-label={t("work_item_tree.plus")}
            onClick={() => showDepth(Math.min(level + 1, height))}
          >
            ＋
          </button>
          <button
            className={button}
            disabled={level <= 1}
            aria-label={t("work_item_tree.minus")}
            onClick={() => showDepth(level - 1)}
          >
            −
          </button>
        </div>
        {height > 0 && (
          <span className="px-2 tabular-nums">
            {t("work_item_tree.level")} {level} / {height}
          </span>
        )}
        <button className={button} disabled={all} onClick={() => showDepth(Infinity)}>
          {t("work_item_tree.expand")}
        </button>
        <button className={button} disabled={level <= 1} onClick={() => showDepth(1)}>
          {t("work_item_tree.collapse")}
        </button>
        {selectedIds.length > 0 && editable && (
          <TypePicker
            slug={slug}
            label={t("work_item_types.change_confirmation.button.default") + " (" + selectedIds.length + ")"}
            disabled={!canEdit || selectedIds.length > 5000}
            onChange={(id) => void assign(visibleSelection(visible, selected), id)}
          />
        )}
        <span className="ml-auto text-secondary tabular-nums" aria-live="polite">
          {visible.length} / {rows.length} {t("work_items")}
        </span>
        <button className={button} aria-label={t("work_item_tree.refresh")} onClick={() => refresh()}>
          ↻
        </button>
      </div>
      {(catalog.error || source.error) && (
        <div role="alert" className="px-page-x py-2">
          {t("something_went_wrong_please_try_again")}{" "}
          <button
            className={button}
            onClick={() => {
              void catalog.refresh();
              refresh();
            }}
          >
            {t("common.retry")}
          </button>
        </div>
      )}
      {tree?.cycle && (
        <div role="alert" className="text-orange-600 px-page-x py-2">
          ⚠ {t("work_item_tree.tree")} · {t("something_went_wrong_please_try_again")}
        </div>
      )}
      <div className="min-h-0 flex-1 overflow-auto" ref={scroller} onScroll={(e) => setTop(e.currentTarget.scrollTop)}>
        {!rows.length ? (
          <div className="p-8 text-center text-secondary">
            {tree ? t("work_item_tree.empty") : !source.error && t("loading")}
          </div>
        ) : (
          <table
            role="treegrid"
            aria-rowcount={visible.length + 1}
            className="w-full border-separate border-spacing-0 whitespace-nowrap"
          >
            <thead className="sticky top-0 z-10">
              <tr>
                <th
                  className="h-11 border-r border-b border-subtle bg-layer-1 px-3 text-left font-medium"
                  style={{ minWidth: width }}
                >
                  <div className="flex items-center gap-3">
                    {editable && (
                      <input
                        type="checkbox"
                        aria-label={t("work_item_tree.select_all")}
                        checked={selectedIds.length === visible.length}
                        onChange={() => {
                          setSelected(new Set(selectedIds.length === visible.length ? [] : visible.map((x) => x.id)));
                          anchor.current = undefined;
                        }}
                      />
                    )}
                    {t("work_items")}
                  </div>
                </th>
                {columns.map((property) => (
                  <SpreadsheetHeaderColumn
                    key={property}
                    {...{ displayProperties, displayFilters, property, isEstimateEnabled, handleDisplayFilterUpdate }}
                  />
                ))}
                <th className="sticky right-0 z-10 min-w-12 border-b border-subtle bg-layer-1">
                  {handleDisplayPropertiesUpdate && (
                    <SpreadsheetColumnsToggle
                      {...{ columns, displayProperties, handleDisplayPropertiesUpdate, isEstimateEnabled }}
                    />
                  )}
                </th>
              </tr>
            </thead>
            <tbody>
              {start > 0 && (
                <tr aria-hidden="true">
                  <td colSpan={100} style={{ height: start * rowHeight }} />
                </tr>
              )}
              {chunk.map((row, i) => {
                const item = loaded.has(row.id) ? issue.getIssueById(row.id) : undefined;
                const expanded = branches.get(row.id) ?? row.level < depth;
                if (!item)
                  return (
                    <tr key={row.id} aria-busy="true">
                      <td colSpan={100} style={{ height: rowHeight }} className="px-4 text-secondary">
                        {t("loading")}
                      </td>
                    </tr>
                  );
                const code = getProjectIdentifierById(projectId) + "-" + item.sequence_id;
                const index = i + start;
                return (
                  <tr
                    key={row.id}
                    data-id={row.id}
                    aria-rowindex={index + 2}
                    aria-level={row.level}
                    aria-selected={selected.has(row.id)}
                    onKeyDown={(e) => move(e, index)}
                    className="hover:bg-layer-1 aria-selected:bg-layer-2"
                  >
                    <td tabIndex={0} className="border-r border-subtle">
                      <div
                        className="flex items-center border-b border-subtle px-3"
                        style={{ height: rowHeight, minWidth: width }}
                      >
                        {editable && (
                          <input
                            type="checkbox"
                            className="mr-3"
                            aria-label={code}
                            checked={selected.has(row.id)}
                            onChange={(e) => select(index, (e.nativeEvent as MouseEvent).shiftKey)}
                          />
                        )}
                        <span className="text-xs w-24 shrink-0 truncate text-secondary" title={code}>
                          {code}
                        </span>
                        <Guides row={row} positions={positions} />
                        {row.children ? (
                          <button
                            className="flex h-7 w-[18px] shrink-0 items-center justify-end rounded hover:bg-layer-2"
                            aria-expanded={expanded}
                            aria-label={code + " · " + t("work_item_tree.level") + " " + row.level}
                            onClick={() => setBranches(new Map(branches).set(row.id, !expanded))}
                          >
                            <svg
                              aria-hidden="true"
                              width="14"
                              height="14"
                              viewBox="0 0 14 14"
                              fill="none"
                              stroke="currentColor"
                              strokeWidth="1.5"
                              style={{ transform: expanded ? "rotate(90deg)" : undefined }}
                            >
                              <path d="m5 2 5 5-5 5" />
                            </svg>
                          </button>
                        ) : (
                          <span className="w-[18px] shrink-0" />
                        )}
                        <TypePicker
                          slug={slug}
                          compact
                          value={item.type_id}
                          disabled={!canEdit}
                          onChange={(id) => void assign([item.id], id)}
                        />
                        <button
                          className="clickable ml-[7px] max-w-96 truncate text-left text-14 hover:underline"
                          title={item.name}
                          onClick={() => handleRedirection(slug, item, isMobile, row.level - 1)}
                        >
                          {item.name}
                        </button>
                      </div>
                    </td>
                    {columns.map((property) => (
                      <IssueColumn
                        key={property}
                        {...{ displayProperties, property, isEstimateEnabled }}
                        issueDetail={
                          property === "sub_issue_count" ? { ...item, sub_issues_count: row.children } : item
                        }
                        disableUserActions={!canEdit}
                        updateIssue={update}
                      />
                    ))}
                    <td className="border-b border-subtle" />
                  </tr>
                );
              })}
              {end < visible.length && (
                <tr aria-hidden="true">
                  <td colSpan={100} style={{ height: (visible.length - end) * rowHeight }} />
                </tr>
              )}
            </tbody>
          </table>
        )}
      </div>
      {quickAddCallback && (
        <div className="border-t border-subtle">
          <QuickAddIssueRoot
            layout={EIssueLayoutTypes.SPREADSHEET}
            QuickAddButton={SpreadsheetAddIssueButton}
            quickAddCallback={async (project, data) => {
              const result = await quickAddCallback(project, data);
              if (result) window.dispatchEvent(new CustomEvent("plane:work-item-created", { detail: result }));
              return result;
            }}
          />
        </div>
      )}
    </div>
  );
});
