/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { EventEmitter } from "node:events";
import { act, createElement } from "react";
import { createRoot } from "react-dom/client";
import type { Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Mock } from "vitest";
import type { Doc } from "yjs";
import { cacheKey } from "../company-sso-cache";
import { CollaborationProvider, useCollaboration } from "../../contexts/collaboration-context";
import { useYjsSetup } from "../use-yjs-setup";

interface TestProvider extends EventEmitter {
  document: Doc;
  configuration: {
    websocketProvider: {
      shouldConnect: boolean;
      disconnect: Mock;
      connect: Mock;
    };
  };
  destroy: Mock;
}

const testState = vi.hoisted(() => ({
  providers: [] as TestProvider[],
  keys: [] as string[],
  drafts: new Map<string, string>(),
  lateSync: undefined as (() => void) | undefined,
}));

vi.mock("@hocuspocus/provider", async () => {
  const { EventEmitter } = await import("node:events");
  const { Doc } = await import("yjs");
  return {
    HocuspocusProvider: class extends EventEmitter {
      document = new Doc();
      configuration = {
        websocketProvider: { shouldConnect: true, disconnect: vi.fn(), connect: vi.fn() },
      };
      destroy = vi.fn(() => {
        this.document.destroy();
        this.removeAllListeners();
      });

      constructor() {
        super();
        testState.providers.push(this);
      }
    },
  };
});

vi.mock("y-indexeddb", () => ({
  IndexeddbPersistence: class {
    doc: Doc;
    constructor(key: string, doc: Doc) {
      this.doc = doc;
      const saved = testState.drafts.get(key);
      if (saved) doc.getText("draft").insert(0, saved);
      testState.keys.push(key);
    }
    on = vi.fn((_event: string, synced: () => void) => {
      testState.lateSync = synced;
    });
    off = vi.fn();
    destroy = vi.fn();
  },
}));

let root: Root;
let container: HTMLDivElement;
let session: ReturnType<typeof useYjsSetup>;

function Harness({ docId }: { docId: string }) {
  session = useYjsSetup({ docId, serverUrl: "ws://localhost/live", authToken: "test-token" });
  return null;
}

beforeEach(async () => {
  Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", true);
  testState.providers.length = 0;
  testState.drafts.clear();
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
  await act(() => root.render(createElement(Harness, { docId: "wiki" })));
});

afterEach(async () => {
  await act(() => root.unmount());
  container.remove();
  Reflect.deleteProperty(globalThis, "IS_REACT_ACT_ENVIRONMENT");
});

describe("collaboration forced disconnection", () => {
  it.each(["document_too_large", "admin_request"])(
    "stops reconnecting after a %s message followed by a v3 close event",
    async (reason) => {
      const provider = testState.providers[0];
      await act(() => {
        provider.emit("stateless", { payload: JSON.stringify({ type: "force_close", reason, code: 4001 }) });
        provider.emit("close", { event: { code: 1000, reason } });
      });

      expect(session?.state.stage).toMatchObject({ kind: "disconnected", error: { type: "forced-close" } });
      expect(session?.state.isServerDisconnected).toBe(true);
      expect(provider.configuration.websocketProvider.shouldConnect).toBe(false);
      expect(provider.configuration.websocketProvider.disconnect).toHaveBeenCalledOnce();
    }
  );

  it.each(["lock", "null", '"force_close"', "[]", '{"action":"error"}', '{"type":"property_updated"}'])(
    "keeps transient-close retries after an unrelated or non-JSON stateless payload: %s",
    async (payload) => {
      const provider = testState.providers[0];
      await act(() => {
        provider.emit("stateless", { payload });
        provider.emit("close", { event: { code: 1006 } });
      });

      expect(session?.state.stage).toEqual({ kind: "reconnecting", attempt: 1 });
      expect(provider.configuration.websocketProvider.shouldConnect).toBe(true);
      expect(provider.configuration.websocketProvider.disconnect).not.toHaveBeenCalled();
    }
  );

  it("removes the listener and clears a pending forced-close signal when switching documents", async () => {
    const previousProvider = testState.providers[0];
    const off = vi.spyOn(previousProvider, "off");
    await act(() => {
      previousProvider.emit("stateless", { payload: '{"type":"force_close"}' });
      root.render(createElement(Harness, { docId: "another-wiki" }));
    });

    expect(off).toHaveBeenCalledWith("stateless", expect.any(Function));
    expect(previousProvider.destroy).toHaveBeenCalledOnce();

    const provider = testState.providers[1];
    await act(() => {
      provider.emit("close", { event: { code: 1006 } });
    });
    expect(session?.state.stage).toEqual({ kind: "reconnecting", attempt: 1 });
    expect(provider.configuration.websocketProvider.shouldConnect).toBe(true);
  });
});

it("isolates keys across accounts, workspaces and escaped separators", () => {
  expect(
    new Set([
      cacheKey("a", "w", "d"),
      cacheKey("b", "w", "d"),
      cacheKey("a", "x", "d"),
      "d",
      cacheKey("a:b", "c", "d"),
      cacheKey("a", "b:c", "d"),
    ]).size
  ).toBe(6);
});

function Content() {
  const { ydoc } = useCollaboration();
  return ydoc.getText("draft").toString() || "empty";
}
it("waits for page access, drops offline sessions and ignores late results after switching users", async () => {
  const show = async (userId: string, signal: AbortSignal, verify: () => Promise<boolean>) => {
    await act(() =>
      root.render(
        createElement(CollaborationProvider, {
          docId: "wiki",
          serverUrl: "ws://localhost/live",
          authToken: "test",
          draftSession: { userId, workspaceId: "w", signal, verify },
          // React requires this prop in the non-JSX createElement overload.
          // oxlint-disable-next-line react/no-children-prop
          children: createElement(Content),
        })
      )
    );
  };
  testState.keys.length = 0;
  testState.drafts.set(cacheKey("a", "w", "wiki"), "secret");
  testState.drafts.set("wiki", "legacy");
  const a = new AbortController();
  let resolve!: (value: boolean) => void;
  const pending = new Promise<boolean>((done) => {
    resolve = done;
  });
  await show("a", a.signal, () => pending);
  expect(testState.keys).toEqual([]);
  expect(container.textContent).toBe("");
  await act(() => resolve(true));
  expect(testState.keys).toEqual([cacheKey("a", "w", "wiki")]);
  const provider = testState.providers.at(-1)!;
  expect(container.textContent).toBe("secret");
  const lateSync = testState.lateSync!;
  await act(() => {
    window.dispatchEvent(new Event("offline"));
  });
  expect(provider.destroy).toHaveBeenCalledOnce();
  expect(container.textContent).toBe("");
  await act(() => {
    a.abort();
    window.dispatchEvent(new Event("online"));
  });
  const b = new AbortController();
  const late = new Promise<boolean>((done) => {
    resolve = done;
  });
  await show("a", new AbortController().signal, () => late);
  await show("b", b.signal, async () => true);
  await act(() => resolve(true));
  await act(() => lateSync());
  expect(container.textContent).toBe("empty");
  expect(testState.keys).toEqual([cacheKey("a", "w", "wiki"), cacheKey("b", "w", "wiki")]);
  await act(() => b.abort());
  expect(container.textContent).toBe("");
  expect(testState.providers.at(-1)?.destroy).toHaveBeenCalledOnce();
});
