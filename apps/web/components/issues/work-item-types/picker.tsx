/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { API_BASE_URL } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { APIService } from "@/services/api.service";
import { useUser } from "@/hooks/store/user";
import { colors, symbols } from "./catalog";
import type { TypeLogo, WorkItemType } from "./catalog";

class WorkItemAPI extends APIService {}
export const workItemAPI = new WorkItemAPI(API_BASE_URL);
export function useWorkItemTypes(slug: string) {
  const { data: user } = useUser();
  const path = "/api/workspaces/" + slug + "/work-item-types/";
  const { data, error, mutate, isLoading } = useSWR<WorkItemType[]>(
    slug && user?.id ? [path, user.id] : null,
    async () => (await workItemAPI.get(path)).data.items,
    { revalidateOnMount: true }
  );
  return { items: error ? [] : (data ?? []), error, refresh: mutate, isLoading, path };
}

const icons = [
  <>
    <circle cx="11" cy="13" r="9" />
    <circle cx="11" cy="13" r="5" />
    <path d="m11 13 9-9m-4 4V4l3-2v3h3l-2 3z" />
  </>,
  <>
    <rect x="4" y="4" width="16" height="18" rx="2" />
    <rect x="8" y="2" width="8" height="5" rx="1" fill="white" />
    <path d="M8 12h8M8 16h5" />
  </>,
  <>
    <rect x="3" y="3" width="18" height="18" rx="4" />
    <path d="m7 12 3.5 3.5L17 9" />
  </>,
  <>
    <path d="M4 21V4c5-6 10 4 16-1v11c-6 5-11-5-16 0" />
  </>,
  <>
    <path d="M9 17h6c0-5 4-4 4-9A7 7 0 0 0 5 8c0 5 4 4 4 9zm1 4h4" />
  </>,
  <>
    <path d="m12 3 10 17H2zM12 9v4m0 3v.3" />
  </>,
  <>
    <path d="M4 3h9l9 9-9 9-9-9z" />
    <circle cx="9" cy="8" r="1.5" />
  </>,
  <>
    <path d="M12 2 20 6v6q0 6-8 10-8-4-8-10V6z" />
    <path d="m8 12 3 3 5-6" />
  </>,
  <>
    <rect x="3" y="5" width="18" height="16" rx="2" />
    <path d="M7 3v4m10-4v4M3 10h18m-14 4h4" />
  </>,
];
export function TypeIcon({ logo }: { logo?: TypeLogo }) {
  const shape = logo && icons[symbols.indexOf(logo.icon)];
  return (
    <svg
      aria-hidden="true"
      className="shrink-0"
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke={(logo && colors[logo.color]) || colors.gray}
      strokeLinecap="round"
      strokeLinejoin="round"
      strokeWidth="2"
    >
      {shape ?? <rect x="4" y="4" width="16" height="16" rx="4" strokeDasharray="3 3" />}
    </svg>
  );
}

type Props = {
  slug: string;
  value?: string | null;
  implicit?: boolean;
  disabled?: boolean;
  compact?: boolean;
  label?: string;
  onChange: (id: string) => void;
};
export const TypePicker = observer(function TypePicker({
  slug,
  value,
  disabled,
  compact,
  implicit,
  label,
  onChange,
}: Props) {
  const { t } = useTranslation();
  const { items, error, refresh } = useWorkItemTypes(slug);
  const item = items.find((x) => (value ? x.id === value : implicit && x.is_default));
  const name = item?.name ?? label ?? t("work_item_tree.unclassified");
  const trigger = useRef<HTMLButtonElement>(null);
  const popup = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!open) return;
    const el = popup.current;
    const button = trigger.current;
    if (!el || !button) return;
    const hide = () => {
      if (!el.matches(":popover-open")) setOpen(false);
    };
    el.addEventListener("toggle", hide);
    el.showPopover();
    const { left, bottom, top } = button.getBoundingClientRect();
    el.style.left = Math.max(4, Math.min(left, window.innerWidth - el.offsetWidth - 6)) + "px";
    el.style.top =
      Math.max(4, bottom + el.offsetHeight + 6 > window.innerHeight ? top - el.offsetHeight - 4 : bottom + 4) + "px";
    el.querySelector("button")?.focus({ preventScroll: true });
    const close = () => setOpen(false);
    const scroll = (event: Event) => {
      if (!el.contains(event.target as Node)) close();
    };
    window.addEventListener("scroll", scroll, true);
    window.addEventListener("resize", close);
    return () => {
      el.removeEventListener("toggle", hide);
      window.removeEventListener("scroll", scroll, true);
      window.removeEventListener("resize", close);
      if (el.matches(":popover-open")) el.hidePopover();
    };
  }, [open]);
  return (
    <>
      <button
        type="button"
        ref={trigger}
        title={name}
        aria-label={t("work_item_types.label") + " · " + name}
        aria-expanded={open}
        className={
          compact
            ? "flex h-7 w-[18px] shrink-0 items-center justify-center rounded hover:bg-layer-2"
            : "flex h-7 max-w-48 items-center gap-1.5 rounded border border-subtle px-2 text-13 hover:bg-layer-2"
        }
        disabled={disabled}
        onClick={() => setOpen(!open)}
      >
        <TypeIcon logo={item?.logo_props} />
        {!compact && <span className="truncate">{name} ▾</span>}
      </button>
      {open && (
        <div
          ref={popup}
          role="group"
          aria-label={t("work_item_types.label")}
          popover="auto"
          className="shadow-lg fixed inset-auto m-0 max-h-[45vh] w-56 max-w-[95vw] overflow-auto rounded-lg border border-subtle bg-surface-1 p-1 text-13 text-primary"
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              e.preventDefault();
              setOpen(false);
              trigger.current?.focus();
            }
          }}
        >
          {error && (
            <button type="button" onClick={() => void refresh()}>
              {t("common.retry")}
            </button>
          )}
          {items.map((x) => (
            <button
              type="button"
              key={x.id}
              aria-pressed={x.id === item?.id}
              className="flex w-full items-center gap-2 rounded px-2 py-1.5 text-left hover:bg-layer-2"
              onClick={() => {
                setOpen(false);
                trigger.current?.focus();
                onChange(x.id);
              }}
            >
              <TypeIcon logo={x.logo_props} />
              <span className="truncate">{x.name}</span>
              {x.id === item?.id && "✓"}
            </button>
          ))}
        </div>
      )}
    </>
  );
});
