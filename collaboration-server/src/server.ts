import { Server, type Extension, type onAuthenticatePayload } from "@hocuspocus/server";
import { Database } from "@hocuspocus/extension-database";

export interface DocumentStore {
  fetch(documentName: string): Promise<Uint8Array | null>;
  store(documentName: string, state: Uint8Array): Promise<void>;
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

  if (options.documentStore) {
    const store = options.documentStore;
    extensions.push(
      new Database({
        fetch: async ({ documentName }) => store.fetch(documentName),
        store: async ({ documentName, state }) => {
          await store.store(documentName, state);
        },
      })
    );
  }

  if (options.extraExtensions?.length) {
    extensions.push(...options.extraExtensions);
  }

  return new Server({
    name: options.name ?? "syncspace-collaboration-server",
    address: options.host ?? "0.0.0.0",
    port: options.port ?? 1234,
    quiet: options.quiet ?? false,
    extensions,
    async onAuthenticate(data: onAuthenticatePayload) {
      if (!options.authenticate) {
        return { user: { id: "anonymous", username: "Anonymous" } };
      }
      const context = await options.authenticate({
        token: data.token,
        documentName: data.documentName,
      });
      return { user: context };
    },
  });
}
