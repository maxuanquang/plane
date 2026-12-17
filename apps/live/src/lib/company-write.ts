/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { IncomingMessage, MessageType } from "@hocuspocus/server";
import type { beforeHandleMessagePayload, Document } from "@hocuspocus/server";
import * as Y from "yjs";
import { getAllDocumentFormatsFromDocumentEditorBinaryData } from "@plane/editor/server";
import { getPageService } from "@/services/page/handler";
import type { HocusPocusServerContext } from "@/types";

// A debounced snapshot may include edits by several users. Stage each change in
// isolation and persist it with its sender before publishing it to other peers.
const pending = new WeakMap<Document, Promise<void>>();
export async function beforeCompanyMessage({ context, document, connection, update }: beforeHandleMessagePayload) {
  const actor = context as HocusPocusServerContext;
  try {
    const message = new IncomingMessage(update);
    if (message.readVarString() !== document.name || !actor.checkAccess) throw new Error();
    const kind = message.readVarUint();
    if (kind === MessageType.BroadcastStateless) throw new Error();
    if (kind === MessageType.Stateless) {
      await actor.checkAccess();
      return;
    }
    if (kind !== MessageType.Sync && kind !== MessageType.SyncReply) return;
    const step = message.readVarUint();
    if (step === 0 || connection.readOnly) return;
    if (step !== 1 && step !== 2) throw new Error();
    const delta = message.readVarUint8Array();
    const save = async () => {
      if (!actor.checkAccess || connection.webSocket.readyState !== 1) throw new Error();
      await actor.checkAccess();
      const copy = new Y.Doc();
      try {
        Y.applyUpdate(copy, Y.encodeStateAsUpdate(document));
        const title = copy.getXmlFragment("title").toJSON();
        let changed = false;
        copy.on("update", () => {
          changed = true;
        });
        Y.applyUpdate(copy, delta);
        // Never let a later sender complete an unvalidated out-of-order edit.
        if (copy.store.pendingStructs || copy.store.pendingDs) throw new Error();
        if (!changed) return;
        const service = getPageService(actor.documentType, actor);
        const data = getAllDocumentFormatsFromDocumentEditorBinaryData(Y.encodeStateAsUpdate(copy), true);
        await service.updateDescriptionBinary(document.name, {
          description_binary: data.contentBinaryEncoded,
          description_json: data.contentJSON,
          description_html: data.contentHTML,
        });
        if (title !== copy.getXmlFragment("title").toJSON()) {
          await service.updatePageProperties(document.name, { data: { name: data.titleHTML ?? "" } });
        }
        // Hocuspocus applies the frame again for its normal sync acknowledgement.
        // Yjs updates are idempotent. Apply here before the next writer takes a copy.
        Y.applyUpdate(document, delta, connection);
      } finally {
        copy.destroy();
      }
    };
    const task = (pending.get(document) ?? Promise.resolve()).then(save);
    pending.set(
      document,
      task.catch(() => undefined)
    );
    await task;
  } catch {
    connection.webSocket.terminate();
    throw new Error("Page access or update failed");
  }
}
