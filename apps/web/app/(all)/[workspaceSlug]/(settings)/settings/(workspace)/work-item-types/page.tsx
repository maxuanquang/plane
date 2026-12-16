/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState, useEffect, useRef } from "react";
import { observer } from "mobx-react";
import { isAxiosError } from "axios";
import { Link, useParams } from "react-router";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { colors, symbols } from "@/components/issues/work-item-types/catalog";
import type { WorkItemType } from "@/components/issues/work-item-types/catalog";
import { TypeIcon, useWorkItemTypes, workItemAPI } from "@/components/issues/work-item-types/picker";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";

const action = "rounded-md border border-subtle px-3 py-1.5 text-13 hover:bg-layer-2 disabled:opacity-50";
const primary = "rounded-md bg-[#09669b] px-3 py-1.5 text-13 text-white hover:brightness-110 disabled:opacity-50";
const field = "mt-1 block w-full rounded-md border border-subtle bg-surface-1 px-3 py-2 text-14";
const blank: WorkItemType = {
  id: "",
  name: "",
  description: "",
  logo_props: { icon: "tag", color: "blue" },
  is_default: false,
};

function Editor({
  initial,
  save,
  close,
}: {
  initial: WorkItemType;
  save: (item: WorkItemType) => Promise<void>;
  close: () => void;
}) {
  const [item, setItem] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  const { t } = useTranslation();
  useEffect(() => {
    const el = dialog.current;
    el?.showModal();
    return () => el?.close();
  }, []);
  const submit = async () => {
    const name = item.name.normalize().trim();
    if (!name) return setError(t("name_is_required"));
    setBusy(true);
    try {
      await save({ ...item, name });
    } catch (err) {
      const code = isAxiosError(err) ? err.response?.data?.code : null;
      setError(
        code === "duplicate_name"
          ? t("work_item_types.create.toast.error.message.conflict", { name })
          : code === "stale_type"
            ? t("work_item_tree.refresh")
            : t("something_went_wrong_please_try_again")
      );
      setBusy(false);
    }
  };
  const logo = item.logo_props;
  return (
    <dialog
      ref={dialog}
      aria-labelledby="type-editor"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close();
      }}
      className="shadow-xl fixed inset-0 m-auto max-h-[90vh] w-[460px] max-w-[95vw] overflow-auto rounded-xl bg-surface-1 p-6 text-13 text-primary backdrop:bg-black/30"
    >
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <h2 id="type-editor" className="text-lg font-semibold">
          {initial.id ? t("work_item_types.update.title") : t("work_item_types.create.title")}
        </h2>
        <label className="block">
          {t("name")} *
          <input
            className={field}
            required
            maxLength={40}
            value={item.name}
            onChange={(e) => {
              setItem({ ...item, name: e.target.value });
              setError("");
            }}
          />
        </label>
        {error && (
          <p className="text-red-500" role="alert">
            {error}
          </p>
        )}
        <label className="block">
          {t("description")}
          <input
            className={field}
            maxLength={100}
            value={item.description ?? ""}
            onChange={(e) => setItem({ ...item, description: e.target.value })}
          />
        </label>
        <fieldset>
          <legend>{t("work_item_tree.icon")}</legend>
          <div className="mt-2 flex flex-wrap gap-2">
            {symbols.map((icon) => (
              <button
                key={icon}
                type="button"
                aria-pressed={icon === logo.icon}
                aria-label={icon}
                className="rounded border border-subtle p-2 aria-pressed:ring-2"
                onClick={() => setItem({ ...item, logo_props: { ...logo, icon } })}
              >
                <TypeIcon logo={{ ...logo, icon }} />
              </button>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend>{t("work_item_tree.color")}</legend>
          <div className="mt-2 flex gap-3">
            {(Object.keys(colors) as (keyof typeof colors)[]).map((color) => (
              <button
                type="button"
                key={color}
                className="size-6 rounded-full text-white"
                style={{ background: colors[color] }}
                aria-label={color}
                aria-pressed={color === logo.color}
                onClick={() => setItem({ ...item, logo_props: { ...logo, color } })}
              >
                {logo.color === color && "✓"}
              </button>
            ))}
          </div>
        </fieldset>
        <div className="flex items-center gap-2 rounded bg-layer-2 p-3">
          <TypeIcon logo={logo} />
          <span className="truncate">{item.name || t("name")}</span>
        </div>
        <label className="flex gap-2">
          <input
            type="checkbox"
            checked={item.is_default}
            disabled={initial.is_default}
            onChange={(e) => setItem({ ...item, is_default: e.target.checked })}
          />
          {t("work_item_types.settings.set_as_default")}
        </label>
        <div className="flex justify-end gap-2">
          <button type="button" disabled={busy} className={action} onClick={close}>
            {t("cancel")}
          </button>
          <button className={primary} disabled={busy}>
            {t("save")}
          </button>
        </div>
      </form>
    </dialog>
  );
}

const Catalog = observer(function Catalog({ slug }: { slug: string }) {
  const { t } = useTranslation();
  const { joinedProjectIds, getProjectById } = useProject();
  const [project, setProject] = useState("");
  const projectId = joinedProjectIds.includes(project) ? project : joinedProjectIds[0];
  const [editing, setEditing] = useState<WorkItemType>();
  const { items, error, isLoading, refresh, path } = useWorkItemTypes(slug);
  const save = async ({ id, ...body }: WorkItemType) => {
    if (id) await workItemAPI.patch(path + id + "/", body);
    else await workItemAPI.post(path, body);
    setEditing(undefined);
    await refresh();
  };
  return (
    <SettingsContentWrapper
      header={
        <span className="text-13">
          {t("workspace_settings.label")}　›　{t("work_item_types.label")}
        </span>
      }
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">{t("work_item_types.label")}</h1>
        <button className={primary} disabled={!!error || isLoading} onClick={() => setEditing(blank)}>
          ＋ {t("work_item_types.create.button")}
        </button>
      </div>
      <p className="mt-2 mb-6 text-14 text-secondary">{t("work_item_tree.shared")}</p>
      {isLoading && t("loading")}
      {error && (
        <button className={action} onClick={() => void refresh()}>
          {t("common.retry")}
        </button>
      )}
      <div className="divide-y divide-subtle rounded-lg border border-subtle">
        {items.map((item) => (
          <div key={item.id} className="flex items-center gap-3 p-4">
            <span className="rounded-lg p-2.5" style={{ backgroundColor: colors[item.logo_props.color] + "16" }}>
              <TypeIcon logo={item.logo_props} />
            </span>
            <div className="min-w-0 flex-1 break-words">
              <div className="text-14 font-medium">
                {item.name}{" "}
                {item.is_default && (
                  <span className="text-xs ml-1 rounded-full bg-[#12825a15] px-2 py-0.5 text-[#13845d]">
                    {t("common.default")}
                  </span>
                )}
              </div>
              <p className="mt-1 text-13 text-secondary">{item.description}</p>
            </div>
            <button className={action} onClick={() => setEditing(item)}>
              {t("edit")}
            </button>
          </div>
        ))}
      </div>
      {items.length > 0 && (
        <section className="mt-8 rounded-lg border border-subtle p-5 text-13">
          <div className="mb-3 flex flex-wrap items-center gap-3">
            <h2 className="mr-auto font-semibold">{t("work_item_tree.example")}</h2>
            {projectId && (
              <>
                <select
                  className="max-w-52 truncate bg-surface-1"
                  aria-label={t("common.project")}
                  value={projectId}
                  onChange={(e) => setProject(e.target.value)}
                >
                  {joinedProjectIds.map((id) => (
                    <option key={id} value={id}>
                      {getProjectById(id)?.name}
                    </option>
                  ))}
                </select>
                <Link className="text-link-primary" to={`/${slug}/projects/${projectId}/issues/`}>
                  {t("work_item_tree.view")} →
                </Link>
              </>
            )}
          </div>
          {items.slice(0, 3).map((x, i) => (
            <div key={x.id} style={{ paddingLeft: i * 22 }} className="flex items-center gap-2 py-1.5">
              {i > 0 && "└"}
              <TypeIcon logo={x.logo_props} />
              <b>{x.name}</b>
              <span className="truncate text-secondary">{x.description}</span>
            </div>
          ))}
        </section>
      )}
      {editing && <Editor initial={editing} save={save} close={() => setEditing(undefined)} />}
    </SettingsContentWrapper>
  );
});

export default observer(function WorkItemTypesPage() {
  const { workspaceSlug = "" } = useParams();
  const { allowPermissions } = useUserPermissions();
  return allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, workspaceSlug) ? (
    <Catalog key={workspaceSlug} slug={workspaceSlug} />
  ) : (
    <NotAuthorizedView section="settings" className="h-auto" />
  );
});
