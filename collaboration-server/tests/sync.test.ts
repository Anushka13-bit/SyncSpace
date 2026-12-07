import { HocuspocusProvider } from "@hocuspocus/provider";
import { describe, expect, it } from "vitest";
import WebSocket from "ws";
import * as Y from "yjs";
import { createFastApiAuthenticator, parseDocumentTarget } from "../src/auth.js";
import { createCollaborationServer, type DocumentStore } from "../src/server.js";
import { decodePgBytea, encodePgBytea } from "../src/store.js";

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

class InMemoryPgStore implements DocumentStore {
  private readonly rows = new Map<string, string>();

  async fetch(documentName: string): Promise<Uint8Array | null> {
    return decodePgBytea(this.rows.get(documentName));
  }

  async store(documentName: string, state: Uint8Array): Promise<void> {
    this.rows.set(documentName, encodePgBytea(state));
  }
}

describe("Yjs + Hocuspocus collaboration", () => {
  it("synchronizes simultaneous edits and awareness between two independent clients", async () => {
    const server = createCollaborationServer({
      host: "127.0.0.1",
      port: 0,
      quiet: true,
    });
    await server.listen();
    const url = `ws://127.0.0.1:${server.address.port}`;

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

  it("enforces FastAPI authentication and workspace/document permissions", async () => {
    const wsId = "11111111-1111-1111-1111-111111111111";
    const docId = "22222222-2222-2222-2222-222222222222";
    const docName = `workspace:${wsId}:doc:${docId}`;

    const mockFetch: typeof fetch = async (input, init) => {
      const auth = (init?.headers as Record<string, string> | undefined)?.Authorization;
      if (String(input).includes(docId) && auth === "Bearer valid-member-jwt") {
        return new Response(
          JSON.stringify({
            user_id: "user-1",
            username: "member_dev",
            avatar_url: null,
            workspace_id: wsId,
            document_id: docId,
            role: "member",
            can_edit: true,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(
        JSON.stringify({ detail: "You are not a member of this workspace." }),
        { status: 403, headers: { "Content-Type": "application/json" } }
      );
    };

    const server = createCollaborationServer({
      host: "127.0.0.1",
      port: 0,
      quiet: true,
      authenticate: createFastApiAuthenticator("http://fastapi.local", mockFetch),
    });
    await server.listen();
    const url = `ws://127.0.0.1:${server.address.port}`;

    // Unauthorized client is rejected
    const badDoc = new Y.Doc();
    let authFailureReason = "";
    const badProvider = new HocuspocusProvider({
      url,
      name: docName,
      document: badDoc,
      token: "outsider-jwt",
      WebSocketPolyfill: WebSocket as unknown as typeof globalThis.WebSocket,
      onAuthenticationFailed: ({ reason }) => {
        authFailureReason = reason || "rejected";
      },
    });

    // Authorized member succeeds
    const goodDoc = new Y.Doc();
    const goodProvider = new HocuspocusProvider({
      url,
      name: docName,
      document: goodDoc,
      token: "valid-member-jwt",
      WebSocketPolyfill: WebSocket as unknown as typeof globalThis.WebSocket,
    });

    try {
      await waitForCondition(() => Boolean(authFailureReason) && goodProvider.isSynced);
      expect(authFailureReason).toBe("permission-denied");
      expect(goodProvider.isSynced).toBe(true);
    } finally {
      badProvider.destroy();
      goodProvider.destroy();
      badDoc.destroy();
      goodDoc.destroy();
      await server.destroy();
    }
  });

  it("persists Yjs state across server restarts and merges offline edits on reconnect", async () => {
    const store = new InMemoryPgStore();
    const docName =
      "workspace:11111111-1111-1111-1111-111111111111:doc:33333333-3333-3333-3333-333333333333";

    // Instance 1: Client A writes initial code
    const server1 = createCollaborationServer({
      host: "127.0.0.1",
      port: 0,
      quiet: true,
      documentStore: store,
    });
    await server1.listen();

    const docA = new Y.Doc();
    const providerA = new HocuspocusProvider({
      url: `ws://127.0.0.1:${server1.address.port}`,
      name: docName,
      document: docA,
      WebSocketPolyfill: WebSocket as unknown as typeof globalThis.WebSocket,
    });

    await waitForCondition(() => providerA.isSynced);
    docA.getText("monaco").insert(0, "export const version = 1;\n");
    // Wait briefly for update to reach server1, then disconnect so Hocuspocus flushes onStoreDocument
    await new Promise((r) => setTimeout(r, 100));
    providerA.disconnect();
    await new Promise((r) => setTimeout(r, 150));
    await server1.destroy();

    // Client A edits offline while disconnected
    docA.getText("monaco").insert(docA.getText("monaco").length, "// offline edit\n");

    // Instance 2 (fresh server after restart) loads persisted state from store
    const server2 = createCollaborationServer({
      host: "127.0.0.1",
      port: 0,
      quiet: true,
      documentStore: store,
    });
    await server2.listen();
    const url2 = `ws://127.0.0.1:${server2.address.port}`;

    const docB = new Y.Doc();
    const providerB = new HocuspocusProvider({
      url: url2,
      name: docName,
      document: docB,
      WebSocketPolyfill: WebSocket as unknown as typeof globalThis.WebSocket,
    });

    try {
      await waitForCondition(() => providerB.isSynced);
      // Persisted state from server1 survived restart
      expect(docB.getText("monaco").toString()).toContain("export const version = 1;");

      // Client B edits online while Client A is still offline
      docB.getText("monaco").insert(docB.getText("monaco").length, "// online edit\n");

      // Reconnect Client A against server2 -> offline + online edits merge via Yjs
      const providerA2 = new HocuspocusProvider({
        url: url2,
        name: docName,
        document: docA,
        WebSocketPolyfill: WebSocket as unknown as typeof globalThis.WebSocket,
      });

      try {
        await waitForCondition(
          () =>
            providerA2.isSynced &&
            docA.getText("monaco").toString() === docB.getText("monaco").toString() &&
            docB.getText("monaco").toString().includes("// offline edit") &&
            docB.getText("monaco").toString().includes("// online edit")
        );
        expect(docA.getText("monaco").toString()).toBe(docB.getText("monaco").toString());
      } finally {
        providerA2.destroy();
      }
    } finally {
      providerA.destroy();
      providerB.destroy();
      docA.destroy();
      docB.destroy();
      await server2.destroy();
    }
  });

  it("parses workspace-prefixed and bare document names safely", () => {
    const wsId = "11111111-1111-1111-1111-111111111111";
    const docId = "22222222-2222-2222-2222-222222222222";
    expect(parseDocumentTarget(`workspace:${wsId}:doc:${docId}`)).toEqual({
      workspaceId: wsId,
      documentId: docId,
    });
    expect(parseDocumentTarget(docId)).toEqual({
      workspaceId: null,
      documentId: docId,
    });
    expect(() => parseDocumentTarget("not-a-uuid")).toThrow(/invalid/i);
  });

  it("synchronizes and persists Y.XmlFragment rich-text notes over the same Hocuspocus server", async () => {
    const store = new InMemoryPgStore();
    const noteName =
      "workspace:11111111-1111-1111-1111-111111111111:doc:44444444-4444-4444-4444-444444444444";

    const server1 = createCollaborationServer({
      host: "127.0.0.1",
      port: 0,
      quiet: true,
      documentStore: store,
    });
    await server1.listen();

    const docA = new Y.Doc();
    const docB = new Y.Doc();
    const url1 = `ws://127.0.0.1:${server1.address.port}`;

    const providerA = new HocuspocusProvider({
      url: url1,
      name: noteName,
      document: docA,
      WebSocketPolyfill: WebSocket as unknown as typeof globalThis.WebSocket,
    });
    const providerB = new HocuspocusProvider({
      url: url1,
      name: noteName,
      document: docB,
      WebSocketPolyfill: WebSocket as unknown as typeof globalThis.WebSocket,
    });

    await waitForCondition(() => providerA.isSynced && providerB.isSynced);

    // Tiptap stores ProseMirror nodes inside Y.XmlFragment("default")
    const fragA = docA.getXmlFragment("default");
    const fragB = docB.getXmlFragment("default");

    docA.transact(() => {
      const heading = new Y.XmlElement("heading");
      heading.setAttribute("level", "1" as unknown as string);
      heading.insert(0, [new Y.XmlText("Meeting Notes")]);
      fragA.insert(0, [heading]);
    });
    docB.transact(() => {
      const para = new Y.XmlElement("paragraph");
      para.insert(0, [new Y.XmlText("Action items")]);
      fragB.insert(fragB.length, [para]);
    });

    await waitForCondition(
      () =>
        fragA.toString() === fragB.toString() &&
        fragA.toString().includes("Meeting Notes") &&
        fragA.toString().includes("Action items")
    );

    providerA.destroy();
    providerB.destroy();
    await new Promise((r) => setTimeout(r, 100));
    await server1.destroy();

    // Restart server and verify persisted XmlFragment loads cleanly
    const server2 = createCollaborationServer({
      host: "127.0.0.1",
      port: 0,
      quiet: true,
      documentStore: store,
    });
    await server2.listen();

    const docC = new Y.Doc();
    const providerC = new HocuspocusProvider({
      url: `ws://127.0.0.1:${server2.address.port}`,
      name: noteName,
      document: docC,
      WebSocketPolyfill: WebSocket as unknown as typeof globalThis.WebSocket,
    });

    try {
      await waitForCondition(() => providerC.isSynced);
      const xml = docC.getXmlFragment("default").toString();
      expect(xml).toContain("Meeting Notes");
      expect(xml).toContain("Action items");
    } finally {
      providerC.destroy();
      docA.destroy();
      docB.destroy();
      docC.destroy();
      await server2.destroy();
    }
  });

  it("exposes /health HTTP endpoint for container health checks", async () => {
    const server = createCollaborationServer({
      host: "127.0.0.1",
      port: 0,
      quiet: true,
    });
    await server.listen();
    try {
      const res = await fetch(`http://127.0.0.1:${server.address.port}/health`);
      expect(res.status).toBe(200);
      const body = (await res.json()) as { status: string; service: string };
      expect(body.status).toBe("ok");
      expect(body.service).toBe("syncspace-collaboration-server");
    } finally {
      await server.destroy();
    }
  });
});
