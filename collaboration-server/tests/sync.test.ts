import { HocuspocusProvider } from "@hocuspocus/provider";
import { describe, expect, it } from "vitest";
import WebSocket from "ws";
import * as Y from "yjs";
import { createCollaborationServer } from "../src/server.js";

function waitForCondition(
  predicate: () => boolean,
  timeoutMs = 5000
): Promise<void> {
  return new Promise((resolve, reject) => {
    const start = Date.now();
    const timer = setInterval(() => {
      if (predicate()) {
        clearInterval(timer);
        resolve();
      } else if (Date.now() - start > timeoutMs) {
        clearInterval(timer);
        reject(new Error("Timed out waiting for collaboration sync"));
      }
    }, 20);
  });
}

describe("Two-session Yjs + Hocuspocus sync", () => {
  it("synchronizes simultaneous edits and awareness between two independent clients", async () => {
    const server = createCollaborationServer({
      host: "127.0.0.1",
      port: 0,
      quiet: true,
    });
    await server.listen();
    const port = server.address.port;
    const url = `ws://127.0.0.1:${port}`;

    const docA = new Y.Doc();
    const docB = new Y.Doc();

    const providerA = new HocuspocusProvider({
      url,
      name: "workspace-1:doc-1",
      document: docA,
      WebSocketPolyfill: WebSocket as unknown as typeof globalThis.WebSocket,
    });

    const providerB = new HocuspocusProvider({
      url,
      name: "workspace-1:doc-1",
      document: docB,
      WebSocketPolyfill: WebSocket as unknown as typeof globalThis.WebSocket,
    });

    try {
      await waitForCondition(() => providerA.isSynced && providerB.isSynced);

      providerA.setAwarenessField("user", { name: "Alice", color: "#10b981" });
      providerB.setAwarenessField("user", { name: "Bob", color: "#38bdf8" });

      const textA = docA.getText("monaco");
      const textB = docB.getText("monaco");

      // Both clients edit simultaneously
      docA.transact(() => {
        textA.insert(0, "const a = 1;\n");
      });
      docB.transact(() => {
        textB.insert(0, "const b = 2;\n");
      });

      await waitForCondition(
        () =>
          textA.toString() === textB.toString() &&
          textA.toString().includes("const a = 1;") &&
          textA.toString().includes("const b = 2;")
      );

      // Verify awareness states propagate between sessions
      await waitForCondition(() => {
        const statesA = Array.from(providerA.awareness?.getStates().values() ?? []);
        return statesA.some((s) => s.user?.name === "Bob");
      });

      expect(textA.toString()).toBe(textB.toString());
    } finally {
      providerA.destroy();
      providerB.destroy();
      docA.destroy();
      docB.destroy();
      await server.destroy();
    }
  });
});
