/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import React, { createContext, useContext, useLayoutEffect, useState } from "react";
import { cacheKey } from "@/hooks/company-sso-cache";
import type { DraftSession } from "@/hooks/company-sso-cache";
// hooks
import { useYjsSetup } from "@/hooks/use-yjs-setup";

export type TCollabValue = NonNullable<ReturnType<typeof useYjsSetup>>;

const CollabContext = createContext<TCollabValue | null>(null);

type CollabProviderProps = Parameters<typeof useYjsSetup>[0] & {
  fallback?: React.ReactNode;
  children: React.ReactNode;
};

export function CollaborationProvider({
  draftSession,
  ...props
}: CollabProviderProps & { draftSession?: DraftSession }) {
  if (!draftSession) return <ConnectedEditor {...props} />;
  return <VerifiedEditor {...props} draft={draftSession} />;
}

function VerifiedEditor({ draft, ...props }: CollabProviderProps & { draft: DraftSession }) {
  const { docId } = props;
  const [grant, setGrant] = useState<{
    reconnect: () => void;
    draft: DraftSession;
    docId: string;
    controller: AbortController;
  } | null>(null);
  useLayoutEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    let attempt: AbortController | undefined;
    const stop = () => {
      clearTimeout(timer);
      attempt?.abort();
      setGrant(null);
    };
    const check = async () => {
      stop();
      if (draft.signal.aborted || !draft.userId || !draft.workspaceId || !docId || !navigator.onLine) return;
      const controller = new AbortController();
      attempt = controller;
      const allowed = await draft.verify(docId).catch(() => false);
      if (allowed && !controller.signal.aborted && !draft.signal.aborted)
        setGrant({
          draft,
          docId,
          controller,
          reconnect: () => {
            stop();
            timer = setTimeout(check, 2000);
          },
        });
    };
    draft.signal.addEventListener("abort", stop);
    window.addEventListener("offline", stop);
    window.addEventListener("online", check);
    void check();
    return () => {
      clearTimeout(timer);
      attempt?.abort();
      draft.signal.removeEventListener("abort", stop);
      window.removeEventListener("offline", stop);
      window.removeEventListener("online", check);
    };
  }, [draft, docId]);
  if (grant?.draft !== draft || grant.docId !== docId || grant.controller.signal.aborted || draft.signal.aborted)
    return <>{props.fallback}</>;
  return (
    <ConnectedEditor
      {...props}
      persistenceKey={cacheKey(draft.userId, draft.workspaceId, docId)}
      reconnect={grant.reconnect}
      signal={grant.controller.signal}
    />
  );
}

function ConnectedEditor({ fallback = null, children, ...args }: CollabProviderProps) {
  const setup = useYjsSetup(args);

  // Only wait for provider setup, not content ready
  // Consumers can check state.isDocReady to gate content rendering
  if (!setup) {
    return <>{fallback}</>;
  }

  return <CollabContext.Provider value={setup}>{children}</CollabContext.Provider>;
}

export function useCollaboration(): TCollabValue {
  const ctx = useContext(CollabContext);
  if (!ctx) {
    throw new Error("useCollaboration must be used inside <CollaborationProvider>");
  }
  return ctx; // guaranteed non-null
}
