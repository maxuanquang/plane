/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { useEffect, useLayoutEffect, useState, useSyncExternalStore } from "react";
import { usePathname } from "next/navigation";
import { useSWRConfig } from "swr";
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
import { LogoSpinner } from "@/components/common/logo-spinner";
import type { SessionFailure } from "@/lib/company-sso/failure";
import { store } from "@/lib/store-context";
import { enableSSO } from "@/services/company-sso.service";

const interactive = "plane.sso.interactive";
const blocked = "plane.sso.blocked";

export function SessionPrompt({
  status,
  retry,
  failure,
}: {
  status: string;
  retry?: () => void;
  failure?: SessionFailure;
}) {
  const { t } = useTranslation();
  const pending = status === "pending";
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-4 bg-canvas">
      {failure && (
        <p role="alert" className="max-w-md px-4 text-center text-primary">
          {failure.code === "LINK_REQUIRED"
            ? t("company_session.link_required")
            : t("something_went_wrong_please_try_again")}
          {failure.request_id && (
            <span className="block break-all">{t("company_session.reference", { id: failure.request_id })}</span>
          )}
        </p>
      )}
      {pending && <p role="alert">{t("company_session.pending")}</p>}
      {status === "out" && <p>{t("company_session.out")}</p>}
      <Button
        variant="primary"
        size="lg"
        stretch="auto"
        label={pending ? t("common.retry") : t("company_session.login")}
        onClick={
          pending
            ? retry
            : () => {
                // Cross Access with a document navigation and discard all previous caches.
                sessionStorage.setItem(interactive, "1");
                window.location.replace("/");
              }
        }
      />
    </main>
  );
}

export function CompanySession({ children }: { children: ReactNode }) {
  const { cache } = useSWRConfig();
  const [session] = useState(enableSSO);
  const pathname = usePathname().replace(/\/$/, "") || "/";
  const status = useSyncExternalStore(session.subscribe, () => session.status);
  const failure = useSyncExternalStore(session.subscribe, () => session.failure);
  const verifying = useSyncExternalStore(session.subscribe, () => session.verifying);
  // Cover portals as well as the application shell. Keep editors and their
  // subscriptions mounted until the server decides whether this session is valid.
  useLayoutEffect(() => {
    if (!verifying) return;
    const body = document.body;
    const { opacity } = body.style;
    const { inert } = body;
    body.style.opacity = "0";
    body.inert = true;
    return () => {
      body.style.opacity = opacity;
      body.inert = inert;
    };
  }, [verifying]);
  const destination = useSyncExternalStore(session.subscribe, () => session.destination);
  const redirect =
    destination &&
    (destination.state !== "active" ||
      /^\/(?:accounts\/.*|login|logout|sign-out|create-workspace|workspace-invitations|onboarding|sign-up)?$/.test(
        pathname
      )) &&
    destination.redirect_to !== pathname
      ? destination.redirect_to
      : undefined;

  useEffect(() => {
    const recheck = () => void session.check();
    const unsubscribe = session.subscribe(() => {
      if (session.status === "ready" || session.status === "loading") return;
      sessionStorage.setItem(blocked, "1");
      for (const key of cache.keys()) if (key !== "INSTANCE_INFORMATION") cache.delete(key);
      if (store.user.data || store.user.isLoading) {
        store.user.reset();
        store.resetOnSignOut(true);
      }
    });
    window.addEventListener("storage", session.sync);
    window.addEventListener("online", recheck);
    window.addEventListener("focus", recheck);
    window.addEventListener("pageshow", recheck);
    if (sessionStorage.getItem(interactive)) {
      sessionStorage.removeItem(interactive);
      sessionStorage.removeItem(blocked);
      if (session.status === "loading") recheck();
      else void session.login();
    } else if (sessionStorage.getItem(blocked) && session.status === "loading") {
      session.lockTab();
    } else recheck();
    return () => {
      unsubscribe();
      window.removeEventListener("storage", session.sync);
      window.removeEventListener("online", recheck);
      window.removeEventListener("focus", recheck);
      window.removeEventListener("pageshow", recheck);
    };
  }, [session, cache]);
  useEffect(() => {
    if (redirect) window.location.replace(redirect);
  }, [redirect]);
  if (status === "loading" || redirect) return <LogoSpinner />;
  if (status !== "ready")
    return <SessionPrompt status={status} failure={failure} retry={() => void session.logout()} />;
  return <>{children}</>;
}
