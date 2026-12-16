/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export const symbols = ["target", "clipboard", "check", "flag", "idea", "alert", "tag", "shield", "calendar"] as const;
export const colors = {
  purple: "#7a44c5",
  blue: "#176ccc",
  green: "#11815d",
  orange: "#cf6706",
  red: "#b93355",
  teal: "#087f99",
  gray: "#64748b",
  pink: "#bb409e",
};
export type TypeLogo = { icon: (typeof symbols)[number]; color: keyof typeof colors };
export type WorkItemType = {
  id: string;
  name: string;
  description?: string;
  logo_props: TypeLogo;
  is_default: boolean;
  updated_at?: string;
};
export function selectedType(workspace: string, choice?: { workspace: string; id: string }) {
  return choice?.workspace === workspace ? choice.id : undefined;
}
