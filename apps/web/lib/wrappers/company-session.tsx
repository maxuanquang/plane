/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { observer } from "mobx-react";
import { Navigate, useLocation } from "react-router";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { EmptyStateDetailed } from "@plane/blocks/empty-state";
import { setToast } from "@plane/blocks/toast";
import { API_BASE_URL } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { LogoSpinner } from "@/components/common/logo-spinner";
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUser, useUserSettings } from "@/hooks/store/user";
import { bootstrapSession, invitationResult, loginPath, pageFor, sameUser } from "@/lib/company-sso/session";
import type { SessionMode } from "@/lib/company-sso/session";

const once = {
  revalidateOnFocus: false,
  revalidateOnReconnect: false,
  revalidateIfStale: false,
  shouldRetryOnError: false,
};

function SessionNotice({ reason, verified }: { reason: "waiting" | "reopen" | "error"; verified?: boolean }) {
  const { signOut } = useUser();
  const { t } = useTranslation();
  const leave = () =>
    signOut().catch(() =>
      setToast({
        type: "error",
        title: t("auth.sign_out.toast.error.title"),
        message: t("auth.sign_out.toast.error.message"),
      })
    );

  return (
    <div className="grid min-h-screen place-items-center bg-canvas px-6">
      <EmptyStateDetailed
        align="center"
        assetKey={reason === "error" ? "invalid-link" : "inbox"}
        assetClassName="size-40"
        title={reason === "error" ? t("auth.company_session.failed") : t("workspace_invites")}
        description={
          reason === "error"
            ? t("something_went_wrong_please_try_again")
            : reason === "reopen"
              ? t("auth.company_session.reopen")
              : t("auth.company_session.waiting")
        }
        customButton={
          <div className="flex flex-wrap justify-center gap-3">
            {verified && reason === "waiting" && (
              <Button
                variant="primary"
                size="md"
                stretch="auto"
                label={t("workspace_invites")}
                onClick={() => window.location.assign("/invitations/")}
              />
            )}
            {reason !== "waiting" && (
              <Button
                variant="primary"
                size="md"
                stretch="auto"
                label={t("go_home")}
                onClick={() => window.location.replace("/")}
              />
            )}
            {/* Invitation documents use no-referrer, which strips Origin on a native form POST.
                Their home button loads a fresh document before offering sign-out. */}
            {reason === "waiting" && (
              <Button size="md" stretch="auto" label={t("sign_out")} variant="secondary" onClick={() => void leave()} />
            )}
          </div>
        }
      />
    </div>
  );
}

const SignedIn = observer(function SignedIn({ mode, children }: { mode: SessionMode; children: ReactNode }) {
  const { pathname, search } = useLocation();
  const { data: user, fetchCurrentUser } = useUser();
  const { data: settings } = useUserSettings();
  const { workspaces } = useWorkspace();
  const { error, isLoading } = useSWR("USER_INFORMATION", fetchCurrentUser, once);
  const [unavailable, setUnavailable] = useState(false);
  const userId = user?.id;

  useEffect(() => {
    if (!userId) return;
    let disposed = false;
    const check = async () => {
      try {
        if (!(await sameUser(API_BASE_URL, userId)) && !disposed) {
          setUnavailable(true);
          window.location.replace(loginPath(true, window.location.pathname, "") ?? "/");
        }
      } catch {
        if (!disposed) setUnavailable(true);
      }
    };
    window.addEventListener("focus", check);
    window.addEventListener("pageshow", check);
    return () => {
      disposed = true;
      window.removeEventListener("focus", check);
      window.removeEventListener("pageshow", check);
    };
  }, [userId]);

  if (isLoading) return <LogoSpinner />;
  if (unavailable || error || !userId) return <SessionNotice reason="error" />;
  const page = pageFor(mode, pathname, search);
  if (page === "waiting" || page === "reopen") return <SessionNotice reason={page} verified={user.is_email_verified} />;
  if (page === "home") {
    const available = Object.values(workspaces);
    const preferred = settings?.workspace?.last_workspace_slug || settings?.workspace?.fallback_workspace_slug;
    const workspace = available.find((item) => item.slug === preferred) ?? available[0];
    const destination = invitationResult(true, workspace?.slug);
    return destination === "/" ? <SessionNotice reason="error" /> : <Navigate replace to={destination} />;
  }
  return <>{children}</>;
});

export function CompanySession({ children }: { children: ReactNode }) {
  const { data, error } = useSWR("COMPANY_SESSION", () => bootstrapSession(API_BASE_URL), once);
  if (error) return <SessionNotice reason="error" />;
  if (!data) return <LogoSpinner />;
  if (data === "off") return <>{children}</>;
  return <SignedIn mode={data}>{children}</SignedIn>;
}
