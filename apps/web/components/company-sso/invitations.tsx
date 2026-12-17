/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { isAxiosError } from "axios";
import { Button } from "@makeplane/propel/components/button";
import { PlaneLogo } from "@plane/blocks/icons";
import { useTranslation } from "@plane/i18n";
import { useUser } from "@/hooks/store/user";
import { AuthenticationWrapper } from "@/lib/wrappers/authentication-wrapper";
import type { Invitation } from "@/lib/company-sso/invitations";
import { inboxState, invitationDestination, invitationFailure, singleFlight } from "@/lib/company-sso/invitations";
import { companySession } from "@/services/company-sso.service";
import { invitations } from "@/services/company-invitation.service";

function failureFor(reason: unknown) {
  const response = isAxiosError(reason) ? reason.response : undefined;
  return invitationFailure(response?.status, response?.data);
}

export function useInvitationActions<T>(load: () => Promise<T[]>) {
  const [items, setItems] = useState<T[]>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ReturnType<typeof invitationFailure>>();
  const [run] = useState(singleFlight);
  const { t } = useTranslation();
  const [refresh] = useState(
    () =>
      (action?: () => Promise<unknown>, navigating = false) =>
        run(async () => {
          setBusy(true);
          setError(undefined);
          try {
            if (action) await action();
            if (navigating) return;
          } catch (reason) {
            setError(failureFor(reason));
          }
          try {
            setItems(await load());
          } catch (reason) {
            setItems(undefined);
            setError((current) => current ?? failureFor(reason));
          } finally {
            setBusy(false);
          }
        })
  );
  // Lists are local to the mounted inbox or scope. Refresh only on explicit
  // actions, so background revalidation cannot replace the revision being read.
  useEffect(() => {
    void refresh();
  }, [refresh]);
  const notice = error && (
    <p className="text-danger-primary" role="alert">
      {error.message === "failed"
        ? t("something_went_wrong_please_try_again")
        : t(`company_invitations.${error.message}`)}
      {error.message !== "failed" && <> {t("company_session.conflict")}</>}
      {error.request_id && (
        <span className="block break-all">{t("company_session.reference", { id: error.request_id })}</span>
      )}
    </p>
  );
  return { items, busy, notice, refresh };
}

export function useRoles() {
  const { t } = useTranslation();
  return [
    { key: 5, label: t("role_details.guest.title") },
    { key: 15, label: t("role_details.member.title") },
    { key: 20, label: t("role_details.admin.title") },
  ];
}

export function InvitationDetails({ item }: { item: Invitation }) {
  const { t } = useTranslation();
  const roles = useRoles();
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-body-sm-regular">
      <dt className="text-secondary">{t("company_invitations.inviter")}</dt>
      <dd>{item.inviter_name}</dd>
      <dt className="text-secondary">{t("role")}</dt>
      <dd>{roles.find((role) => role.key === item.role)?.label}</dd>
      <dt className="text-secondary">{t("company_invitations.expires")}</dt>
      <dd>
        <time dateTime={item.expires_at}>{new Date(item.expires_at).toLocaleString()}</time>
      </dd>
    </dl>
  );
}

const Inbox = observer(function Inbox() {
  const { t } = useTranslation();
  const { data, signOut } = useUser();
  const [deferred, setDeferred] = useState<string[]>([]);
  const { items, busy, notice, refresh } = useInvitationActions(() => invitations.list());
  const state = companySession?.destination?.state;
  const visible = items?.filter((item) => !deferred.includes(item.id));
  const view = inboxState(state, visible?.length ?? 0);
  const join = (item: Invitation) =>
    refresh(async () => {
      await invitations.accept(item);
      // A full navigation refreshes permissions through the session gate.
      window.location.replace(invitationDestination(item));
    }, true);
  return (
    <main className="h-screen overflow-y-auto bg-canvas px-5 py-16 text-primary">
      <div className="mx-auto flex max-w-xl flex-col gap-6 break-words">
        <PlaneLogo className="h-8 w-auto self-start" />
        <header>
          <h1 className="text-h4-semibold">{t("company_invitations.identity")}</h1>
          <p className="mt-1 text-body-sm-regular text-secondary">{data?.email}</p>
        </header>
        {notice}
        {visible &&
          (view === "waiting" ? (
            <div className="text-body-md-regular">
              <p>{t("company_invitations.waiting")}</p>
              <p>{t("company_invitations.contact")}</p>
            </div>
          ) : view === "empty" ? (
            <p>{t("no_pending_invites")}</p>
          ) : (
            <section className="space-y-3">
              <h2 className="text-h5-medium">{t("invitations")}</h2>
              {visible.map((item) => (
                <article key={item.id} className="space-y-3 rounded-lg border border-subtle bg-surface-1 p-4">
                  <h3 className="text-body-md-semibold">
                    {item.workspace_name}
                    {item.project_name && <> / {item.project_name}</>}
                  </h3>
                  <InvitationDetails item={item} />
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="primary"
                      size="md"
                      stretch="auto"
                      label={t("common.join")}
                      disabled={busy}
                      onClick={() => void join(item)}
                    />
                    <Button
                      variant="secondary"
                      size="md"
                      stretch="auto"
                      label={t("company_invitations.defer")}
                      disabled={busy}
                      onClick={() => setDeferred((prev) => [...prev, item.id])}
                    />
                  </div>
                </article>
              ))}
            </section>
          ))}
        <footer className="flex flex-wrap gap-2 border-t border-subtle pt-4">
          <Button
            variant={view === "waiting" ? "primary" : "secondary"}
            size="lg"
            stretch="auto"
            disabled={busy}
            label={t("company_invitations.check")}
            onClick={() => {
              setDeferred([]);
              void refresh();
            }}
          />
          {state === "active" && (
            <Button
              variant="secondary"
              size="lg"
              stretch="auto"
              label={t("go_home")}
              onClick={() => window.location.assign("/")}
            />
          )}
          <Button
            variant="secondary"
            size="lg"
            stretch="auto"
            label={t("company_invitations.logout")}
            onClick={() => void signOut()}
          />
        </footer>
      </div>
    </main>
  );
});

export function CompanyInvitations() {
  return (
    <AuthenticationWrapper>
      <Inbox />
    </AuthenticationWrapper>
  );
}
