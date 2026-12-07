import { Server, type Extension, type onAuthenticatePayload } from "@hocuspocus/server";
import { Database } from "@hocuspocus/extension-database";
import { logJson } from "./logger.js";

export interface DocumentStore {
  fetch(documentName: string): Promise<Uint8Array | null>;
  store(documentName: string, state: Uint8Array, lastEditedBy?: string): Promise<void>;
}

export interface CollaboratorContext {
  userId: string;
  username: string;
  avatarUrl: string | null;
  workspaceId: string;
  documentId: string;
  role: string;
}

export type AuthVerifier = (args: {
  token: string;
  documentName: string;
}) => Promise<CollaboratorContext>;

export interface CollaborationServerOptions {
  host?: string;
  port?: number;
  name?: string;
  quiet?: boolean;
  authenticate?: AuthVerifier;
  documentStore?: DocumentStore;
  extraExtensions?: Extension[];
}

export function createCollaborationServer(
  options: CollaborationServerOptions = {}
): Server {
  const extensions: Extension[] = [];
  const lastEditorByDoc = new Map<string, string>();

  if (options.documentStore) {
    const store = options.documentStore;
    extensions.push(
      new Database({
        fetch: async ({ documentName }) => store.fetch(documentName),
        store: async ({ documentName, state }) => {
          await store.store(documentName, state, lastEditorByDoc.get(documentName));
        },
      })
    );
  }

  if (options.extraExtensions?.length) {
    extensions.push(...options.extraExtensions);
  }

  return new Server({
    name: options.name ?? "syncspace-collaboration-server",
    address: configOrDefault(options.host, "0.0.0.0"),
    port: options.port ?? 1234,
    quiet: options.quiet ?? false,
    extensions,
    async onRequest({ request, response }) {
      if (request.url === "/health") {
        response.writeHead(200, { "Content-Type": "application/json" });
        response.end(
          JSON.stringify({
            status: "ok",
            service: "syncspace-collaboration-server",
          })
        );
        throw null;
      }
    },
    async onAuthenticate(data: onAuthenticatePayload) {
      if (!options.authenticate) {
        return { user: { id: "anonymous", username: "Anonymous" } };
      }
      try {
        const context = await options.authenticate({
          token: data.token,
          documentName: data.documentName,
        });
        return { user: context };
      } catch (error) {
        logJson("warn", "collab.auth_failed", {
          documentName: data.documentName,
          reason: error instanceof Error ? error.message : "Unauthorized",
        });
        throw error;
      }
    },
    async onConnect(data) {
      logJson("info", "collab.connected", {
        documentName: data.documentName,
        socketId: data.socketId,
      });
    },
    async onDisconnect(data) {
      logJson("info", "collab.disconnected", {
        documentName: data.documentName,
        socketId: data.socketId,
        clientsCount: data.clientsCount,
      });
    },
    async onChange(data) {
      const user = (data.context as { user?: CollaboratorContext } | undefined)?.user;
      if (user?.userId) {
        lastEditorByDoc.set(data.documentName, user.userId);
      }
    },
    async afterUnloadDocument(data) {
      lastEditorByDoc.delete(data.documentName);
    },
  });
}

function configOrDefault(value: string | undefined, fallback: string): string {
  return value ?? fallback;
}
