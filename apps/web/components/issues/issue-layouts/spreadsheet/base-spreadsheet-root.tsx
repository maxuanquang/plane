/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { FC } from "react";
import { useCallback, useEffect, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import { ALL_ISSUES, EIssueFilterType, EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { EIssuesStoreType, type IIssueDisplayFilterOptions, type IIssueDisplayProperties } from "@plane/types";
import { EIssueLayoutTypes } from "@plane/types";
// hooks
import { useIssues } from "@/hooks/store/use-issues";
import { useTranslation } from "@plane/i18n";
import { TreeView } from "./tree-view";
import { useUser, useUserPermissions } from "@/hooks/store/user";
import { useIssueStoreType } from "@/hooks/use-issue-layout-store";
import { useIssuesActions } from "@/hooks/use-issues-actions";
// local imports
import { IssueLayoutHOC } from "../issue-layout-HOC";
import type { IQuickActionProps, TRenderQuickActions } from "../list/list-view-types";
import { SpreadsheetView } from "./spreadsheet-view";

export type SpreadsheetStoreType =
  | EIssuesStoreType.PROJECT
  | EIssuesStoreType.MODULE
  | EIssuesStoreType.CYCLE
  | EIssuesStoreType.PROJECT_VIEW
  | EIssuesStoreType.TEAM
  | EIssuesStoreType.TEAM_VIEW
  | EIssuesStoreType.EPIC;

interface IBaseSpreadsheetRoot {
  QuickActions: FC<IQuickActionProps>;
  canEditPropertiesBasedOnProject?: (projectId: string) => boolean;
  isCompletedCycle?: boolean;
  viewId?: string | undefined;
  isEpic?: boolean;
}

export const BaseSpreadsheetRoot = observer(function BaseSpreadsheetRoot(props: IBaseSpreadsheetRoot) {
  const { QuickActions, canEditPropertiesBasedOnProject, isCompletedCycle = false, viewId, isEpic = false } = props;
  // router
  const { projectId, workspaceSlug, viewId: routeView } = useParams();
  const { data: user } = useUser();
  const { t } = useTranslation();
  // store hooks
  const storeType = useIssueStoreType() as SpreadsheetStoreType;
  const { allowPermissions } = useUserPermissions();
  const { issues, issuesFilter } = useIssues(storeType);
  const {
    fetchIssues,
    fetchNextIssues,
    quickAddIssue,
    updateIssue,
    removeIssue,
    removeIssueFromView,
    archiveIssue,
    restoreIssue,
    updateFilters,
  } = useIssuesActions(storeType);
  // derived values
  const { enableInlineEditing, enableQuickAdd, enableIssueCreation } = issues?.viewFlags || {};
  // user role validation
  const isEditingAllowed = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.PROJECT
  );

  const supportTree =
    !!user &&
    !!workspaceSlug &&
    !!projectId &&
    !isEpic &&
    (storeType === EIssuesStoreType.PROJECT || storeType === EIssuesStoreType.PROJECT_VIEW);
  const preference = ["plane-tree", user?.id, workspaceSlug, projectId, viewId ?? routeView ?? "project"].join(":");
  const [choice, setChoice] = useState<{ key: string; active: boolean }>();
  const active = supportTree && (choice?.key === preference ? choice.active : localStorage.getItem(preference) === "1");
  const toggle = () => {
    setChoice({ key: preference, active: !active });
    localStorage.setItem(preference, active ? "0" : "1");
  };
  useEffect(() => {
    if (!active) fetchIssues("init-loader", { canGroup: false, perPageCount: 100 }, viewId);
  }, [fetchIssues, storeType, viewId, active]);

  const canEditProperties = useCallback(
    (id: string | undefined) => {
      const isEditingAllowedBasedOnProject =
        canEditPropertiesBasedOnProject && id ? canEditPropertiesBasedOnProject(id) : isEditingAllowed;

      return enableInlineEditing && isEditingAllowedBasedOnProject;
    },
    [canEditPropertiesBasedOnProject, enableInlineEditing, isEditingAllowed]
  );

  const issueIds = issues.groupedIssueIds?.[ALL_ISSUES] ?? [];
  const nextPageResults = issues.getPaginationData(ALL_ISSUES, undefined)?.nextPageResults;

  const handleDisplayFiltersUpdate = useCallback(
    (updatedDisplayFilter: Partial<IIssueDisplayFilterOptions>) => {
      updateFilters(projectId?.toString() ?? "", EIssueFilterType.DISPLAY_FILTERS, {
        ...updatedDisplayFilter,
      });
    },
    [projectId, updateFilters]
  );

  const handleDisplayPropertiesUpdate = useCallback(
    (updatedDisplayProperties: Partial<IIssueDisplayProperties>) => {
      updateFilters(projectId?.toString() ?? "", EIssueFilterType.DISPLAY_PROPERTIES, updatedDisplayProperties);
    },
    [projectId, updateFilters]
  );

  const renderQuickActions: TRenderQuickActions = useCallback(
    ({ issue, parentRef, customActionButton, placement, portalElement }) => (
      <QuickActions
        parentRef={parentRef}
        customActionButton={customActionButton}
        issue={issue}
        handleDelete={async () => removeIssue(issue.project_id, issue.id)}
        handleUpdate={async (data) => updateIssue && updateIssue(issue.project_id, issue.id, data)}
        handleRemoveFromView={async () => removeIssueFromView && removeIssueFromView(issue.project_id, issue.id)}
        handleArchive={async () => archiveIssue && archiveIssue(issue.project_id, issue.id)}
        handleRestore={async () => restoreIssue && restoreIssue(issue.project_id, issue.id)}
        portalElement={portalElement}
        readOnly={!canEditProperties(issue.project_id ?? undefined) || isCompletedCycle}
        placements={placement}
      />
    ),
    [
      QuickActions,
      isCompletedCycle,
      canEditProperties,
      removeIssue,
      updateIssue,
      removeIssueFromView,
      archiveIssue,
      restoreIssue,
    ]
  );

  const button = (
    <button
      type="button"
      aria-pressed={active}
      className="flex shrink-0 items-center gap-1.5 rounded-md border border-subtle px-2 py-1 text-13 font-medium hover:bg-layer-2 aria-pressed:text-link-primary"
      onClick={toggle}
    >
      <svg
        width="16"
        height="16"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.7"
        viewBox="0 0 24 24"
        aria-hidden="true"
      >
        <rect x="3" y="3" width="6" height="5" rx="1" />
        <path d="M6 8v10h7M6 11h7" />
        <rect x="13" y="9" width="8" height="4" rx="1" />
        <rect x="13" y="16" width="8" height="4" rx="1" />
      </svg>
      {active ? t("work_item_tree.flat") : t("work_item_tree.tree")}
    </button>
  );
  if (active) {
    const filters = issuesFilter.issueFilters;
    const query = JSON.stringify({
      filters: JSON.stringify(filters?.richFilters ?? {}),
      order_by: filters?.displayFilters?.order_by,
    });
    return (
      <TreeView
        key={preference + query}
        preference={preference}
        toggle={button}
        projectId={String(projectId)}
        slug={String(workspaceSlug)}
        query={query}
        displayProperties={filters?.displayProperties ?? {}}
        displayFilters={filters?.displayFilters ?? {}}
        handleDisplayFilterUpdate={handleDisplayFiltersUpdate}
        handleDisplayPropertiesUpdate={handleDisplayPropertiesUpdate}
        editable={!!canEditProperties(String(projectId))}
        updateIssue={updateIssue}
        quickAddCallback={enableQuickAdd && enableIssueCreation && isEditingAllowed ? quickAddIssue : undefined}
      />
    );
  }
  if (!Array.isArray(issueIds) && !supportTree) return null;

  const flat = (
    <IssueLayoutHOC layout={EIssueLayoutTypes.SPREADSHEET}>
      <SpreadsheetView
        displayProperties={issuesFilter.issueFilters?.displayProperties ?? {}}
        displayFilters={issuesFilter.issueFilters?.displayFilters ?? {}}
        handleDisplayFilterUpdate={handleDisplayFiltersUpdate}
        handleDisplayPropertiesUpdate={handleDisplayPropertiesUpdate}
        issueIds={Array.isArray(issueIds) ? issueIds : []}
        quickActions={renderQuickActions}
        updateIssue={updateIssue}
        canEditProperties={canEditProperties}
        quickAddCallback={quickAddIssue}
        enableQuickCreateIssue={enableQuickAdd}
        disableIssueCreation={!enableIssueCreation || !isEditingAllowed || isCompletedCycle}
        canLoadMoreIssues={!!nextPageResults}
        loadMoreIssues={fetchNextIssues}
        isEpic={isEpic}
      />
    </IssueLayoutHOC>
  );
  if (!supportTree) return flat;
  return (
    <div className="flex size-full min-h-0 flex-col">
      <div className="flex shrink-0 border-b border-subtle px-page-x py-1.5">{button}</div>
      <div className="min-h-0 flex-1">{flat}</div>
    </div>
  );
});
