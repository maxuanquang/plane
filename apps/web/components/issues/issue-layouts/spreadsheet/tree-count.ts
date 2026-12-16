/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import { useLocation } from "react-router";
import { observable, runInAction } from "mobx";

// Headers live outside the spreadsheet. Keep their count scoped to the mounted route.
const counts = observable.map<string, number>();
export function useTreeCount() {
  const { pathname } = useLocation();
  return counts.get(pathname);
}
export function usePublishTreeCount(count: number) {
  const { pathname } = useLocation();
  useEffect(() => {
    runInAction(() => counts.set(pathname, count));
    return () => {
      runInAction(() => counts.delete(pathname));
    };
  }, [pathname, count]);
}
