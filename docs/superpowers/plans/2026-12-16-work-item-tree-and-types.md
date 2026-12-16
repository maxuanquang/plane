# Work item tree and types implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the approved workspace type catalog and free hierarchy in project spreadsheets.

**Architecture:** Reuse the Plane models. Expose an ordered visibility projection and batch detail API. Keep the projection separate from canonical issue data and apply the same permissions on both sides.

**Tech Stack:** Django, DRF, PostgreSQL, React, MobX, TypeScript, Plane i18n.

**Spec:** [Design v1.1](../specs/2026-12-16-work-item-tree-and-types-design.md)

## Global Constraints

- Branch from preview 64bcbdf. Keep the v1.5.2 deployment recoverable and leave the PR open.
- Respect active workspace and project permissions. Never expose a hidden parent or mutate a hierarchy through filtering.
- No new database tables or columns. No cross-project parenting. No rank imposed by type.
- Workspace defaults Mục tiêu, Kế hoạch, Công việc. Name 1–40, description up to 100. Nine icons and eight colors. Never reset old assignments on default changes.
- Tree only in project and project view spreadsheets. Root level 1, initial threshold 4, row batches at most 100, selection at most 5,000 per transaction.
- Test with isolated fixtures. No credentials, dumps or machine configuration in the repository.

## Review Focus

1. Empty flat results must not disable tree navigation.
2. A parent may be outside a 100-row request, filtered out or invisible.
3. Draft conversion may race a change of default.
4. Simultaneous edits must not create a cycle or lose an assignment.
5. Closing a branch must prune selections and pending responses.

---

### Task 1: Workspace catalog and existing data

**Files:** `apps/api/plane/db/models/{issue_type,issue,workspace}.py`, generated db migration and lockfile, `apps/api/plane/app/{urls/issue,views/issue/types}.py`, `apps/api/plane/utils/work_item_types.py`, `apps/api/plane/tests/contract/test_tree.py`.

**Interfaces:** `ensure_types(workspace)`, `default_type(workspace_id)`, GET/POST work-item-types/ and PATCH by ID. Responses use the spec's snake case.

- [ ] Add `test_catalog` asserting three types, exactly one default, duplicate NFC/NFD rejected and stale update 409. Add `test_catalog_permissions` for read versus write. Run `cd apps/api && .venv/bin/pytest plane/tests/contract/test_tree.py -k catalog`. Expected: missing endpoint before changes.
- [ ] Implement normalized constraints, guarded data migration with seed in an atomic workspace creation, transactional catalog and allowed values. Generate with `python manage.py makemigrations db -n work_item_tree`. Check preflight stops on unconfirmed legacy scope without writing. Validate a second run preserves defaults.
- [ ] Re-run catalog tests expecting PASS, run `python manage.py makemigrations --check --dry-run` expecting no drift. Commit with `git commit -m "feat: add workspace work item catalog"` after staging task files.

### Task 2: Safe writes, visibility and tree endpoints

**Files:** `apps/api/plane/app/{views/issue/{tree,base,sub_issue},serializers/{issue,draft},views/workspace/draft,urls/issue}.py`, `apps/api/plane/api/serializers/issue.py`, `apps/api/plane/utils/{grouper,issue_tree}.py`, `apps/api/plane/tests/contract/test_tree.py`.

**Interfaces:** Task 1 types, `validate_parent(project_id, issue_ids, parent_id)`, `GET issues/tree/` returns nodes, `POST issues/tree/rows/` returns items, `POST issues/tree/type/` changes selected visible types.

- [ ] Add tests for C04–C07 and L03–L06. `test_tree` checks visible parents, counts, sibling order and a child fetched alone. `test_guest` checks restricted guest, hidden parent, missing membership and read-only access. `test_writes` checks atomic multi-assignment, old NULLs and draft default. Run `cd apps/api && .venv/bin/pytest plane/tests/contract/test_tree.py`. Expected: new tests fail before implementation.
- [ ] Implement current project filtering and deterministic order with one visibility rule. Return only allowed projection fields. Serialize parent changes with the existing project advisory lock. Cover single, bulk and integration writes and preserve explicit draft types.
- [ ] Re-run the contract file expecting PASS. Use separate database transactions to check concurrent reparenting, edits and default changes. Commit staged files with `git commit -m "feat: project work item hierarchy and safe assignments"`.

### Task 3: Workspace settings and create form

**Files:** `apps/web/components/issues/work-item-types/`, `apps/web/components/issues/issue-modal/form.tsx`, `apps/web/app/routes/core.ts`, `apps/web/app/(all)/[workspaceSlug]/(settings)/settings/(workspace)/work-item-types/page.tsx`, `packages/constants/src/settings/workspace.ts`, settings types, sidebar icons and `packages/i18n/src/locales/*/work-item-type.json`.

**Interfaces:** consume Task 1 catalog. `useWorkItemTypes(slug)` returns items, error, refresh. `TypePicker` takes a selected ID, disabled status and onChange.

- [ ] Write `apps/web/components/issues/work-item-types/catalog.test.ts` asserting defaults are implicit until manual selection and workspace switches reset selection. Run `node --experimental-strip-types --test apps/web/components/issues/work-item-types/catalog.test.ts`. Expected: missing module.
- [ ] Implement the admin editor, preview, sample, settings route and shared picker. Cover L01–L05, Vietnamese labels, focus, retries and conflicts.
- [ ] Repeat test expecting PASS. Run `corepack pnpm --filter @plane/i18n sync:check` and web type checks. Commit staged files with `git commit -m "feat: configure types and choose them in the work item form"`.

### Task 4: Tree projection and spreadsheet integration

**Files:** `apps/web/components/issues/issue-layouts/spreadsheet/{tree.ts,tree.test.ts,tree-view.tsx,base-spreadsheet-root.tsx,issue-row.tsx,spreadsheet-header.tsx}` and localized controls.

**Interfaces:** Task 2 projection and rows, Task 3 type picker. `buildTree(nodes)` returns ordered rows and max depth. `visibleRows(rows, depth, overrides)` computes current rows. Selection intersects visible IDs on every write.

- [ ] Add `tree.test.ts` for C01–C03, a 5,000-deep chain, cycles, duplicate IDs, collapse preserving descendants and selection pruning. Run `node --experimental-strip-types --test apps/web/components/issues/issue-layouts/spreadsheet/tree.test.ts`. Expected: missing module.
- [ ] Integrate opt-in tree before the empty state, per-user preferences, scoped query lifecycle, batch caching, keyboard navigation, virtual rows and independent type edits. Ignore responses from earlier views or edits. Keep flat layout intact.
- [ ] Repeat test expecting PASS. Run `corepack pnpm --filter web check:types` and `corepack pnpm turbo run build --filter=web`. Commit staged files with `git commit -m "feat: display work items as an interactive spreadsheet tree"`.

### Task 5: Release verification and deployment

**Files:** `docs/superpowers/verification/work-item-tree.md`, test-only browser harness and operational notes. Runtime paths and credentials stay outside Git.

**Interfaces:** candidate build and API from Tasks 1–4. Check C01–C07, L01–L07 and T01 against the candidate.

- [ ] Exercise the release checks on the baseline and confirm missing workspace type and tree endpoints. Create an isolated copy of the database and verify restore before switching any service.
- [ ] Test real forms, guest access, saved view with only children matching, stale loads, keyboard, multi-row selection and the benchmark in section 5.4 using synthetic data. Record observed results and fixes, including any target missed. Verify migration compatibility, Git diff, lint and tests, and commission a whole-branch review.
- [ ] Commit the evidence with `git commit -m "docs: record tree release verification"`. Push only to the PR branch. Deploy that candidate to the existing Ubuntu Plane trial without changing Access or other services. Verify the running version, counts, type defaults and live requests. On failure restore the previous version. Record actual release evidence.
