/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { Input, InputGroup } from "@makeplane/propel/components/input";
import { Select } from "@plane/blocks/select";
import { useTranslation } from "@plane/i18n";
import type { InvitationScope } from "@/lib/company-sso/invitations";
import { useProject } from "@/hooks/store/use-project";
import { invitations } from "@/services/company-invitation.service";
import { InvitationDetails, useInvitationActions, useRoles } from "./invitations";

function RoleSelect({ value, onChange }: { value?: number; onChange: (key: number) => void }) {
  const roles = useRoles();
  const { t } = useTranslation();
  const selected = roles.find((role) => role.key === value);
  return (
    <div className="w-36">
      <Select
        value={selected ?? null}
        onChange={(key) => onChange(Number(key))}
        getValues={() => roles}
        getOptionValue={(role) => String(role.key)}
        getOptionLabel={(role) => role.label}
        showSearch={false}
        pinSelected={false}
      >
        <Select.Trigger variant="select-2xl">{selected?.label ?? t("role")}</Select.Trigger>
      </Select>
    </div>
  );
}

export function ManageInvitations({ scope, onClose }: { scope: InvitationScope; onClose: () => void }) {
  const { t } = useTranslation();
  const { getProjectById } = useProject();
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<number>();
  const [edits, setEdits] = useState<Record<string, number>>({});
  const { items, busy, notice, refresh } = useInvitationActions(() => invitations.list(scope));
  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent size="md">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>
                {t("invitations")} · {scope.workspaceSlug}
                {scope.projectId && <> / {getProjectById(scope.projectId)?.name ?? scope.projectId}</>}
              </DialogTitle>
            </DialogHeading>
          </DialogHeader>
          <DialogBody>
            <div className="space-y-4">
              <form
                className="flex flex-wrap items-center gap-2"
                onSubmit={(event) => {
                  event.preventDefault();
                  if (!role || !email.trim()) return;
                  void refresh(async () => {
                    await invitations.invite(scope, email.trim(), role);
                    setEmail("");
                    setRole(undefined);
                  });
                }}
              >
                <div className="min-w-40 flex-1">
                  <InputGroup size="2xl">
                    <Input
                      size="2xl"
                      required
                      type="email"
                      aria-label={t("email")}
                      placeholder={t("email")}
                      value={email}
                      disabled={busy}
                      onChange={(event) => setEmail(event.target.value)}
                    />
                  </InputGroup>
                </div>
                <RoleSelect value={role} onChange={setRole} />
                <Button
                  type="submit"
                  variant="primary"
                  size="lg"
                  stretch="auto"
                  disabled={busy || !email.trim() || !role || !items}
                  label={t("common.invite")}
                />
              </form>
              {notice}
              {items?.length === 0 && <p className="text-secondary">{t("no_pending_invites")}</p>}
              {items?.map((item) => {
                const key = `${item.id}:${item.revision}`;
                const next = edits[key] ?? item.role;
                return (
                  <article key={key} className="space-y-2 border-t border-subtle pt-3 break-words">
                    <h3 className="text-body-sm-semibold">{item.email}</h3>
                    <InvitationDetails item={item} />
                    <div className="flex flex-wrap items-center gap-2">
                      {!scope.projectId && (
                        <>
                          <RoleSelect
                            value={next}
                            onChange={(selected) => setEdits((prev) => ({ ...prev, [key]: selected }))}
                          />
                          <Button
                            variant="secondary"
                            size="md"
                            stretch="auto"
                            label={t("save")}
                            disabled={busy || next === item.role}
                            onClick={() => void refresh(() => invitations.revise(scope.workspaceSlug, item, next))}
                          />
                        </>
                      )}
                      <Button
                        variant="secondary"
                        size="md"
                        stretch="auto"
                        label={t("company_invitations.revoke")}
                        disabled={busy}
                        onClick={() => void refresh(() => invitations.revoke(scope, item.id))}
                      />
                    </div>
                  </article>
                );
              })}
              <div className="flex flex-wrap justify-end gap-2">
                <Button
                  variant="secondary"
                  size="md"
                  stretch="auto"
                  label={t("company_invitations.check")}
                  disabled={busy}
                  onClick={() => void refresh()}
                />
                <Button variant="secondary" size="md" stretch="auto" label={t("close")} onClick={onClose} />
              </div>
            </div>
          </DialogBody>
        </DialogMain>
      </DialogContent>
    </Dialog>
  );
}
