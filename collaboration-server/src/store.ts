import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { parseDocumentTarget } from "./auth.js";
import type { DocumentStore } from "./server.js";

export function encodePgBytea(state: Uint8Array): string {
  return `\\x${Buffer.from(state).toString("hex")}`;
}

export function decodePgBytea(raw: string | null | undefined): Uint8Array | null {
  if (!raw) return null;
  if (raw.startsWith("\\x") || raw.startsWith("\\X")) {
    const hex = raw.slice(2);
    if (!hex) return null;
    return new Uint8Array(Buffer.from(hex, "hex"));
  }
  return new Uint8Array(Buffer.from(raw, "base64"));
}

export class SupabaseDocumentStore implements DocumentStore {
  private readonly client: SupabaseClient;

  constructor(supabaseUrl: string, serviceRoleKey: string) {
    this.client = createClient(supabaseUrl, serviceRoleKey, {
      auth: { persistSession: false, autoRefreshToken: false },
    });
  }

  async fetch(documentName: string): Promise<Uint8Array | null> {
    const { workspaceId, documentId } = parseDocumentTarget(documentName);
    let query = this.client
      .from("documents")
      .select("yjs_state")
      .eq("id", documentId);

    if (workspaceId) {
      query = query.eq("workspace_id", workspaceId);
    }

    const { data, error } = await query.maybeSingle();
    if (error) {
      throw new Error(`Failed to fetch document state: ${error.message}`);
    }
    return decodePgBytea(data?.yjs_state as string | null | undefined);
  }

  async store(
    documentName: string,
    state: Uint8Array,
    lastEditedBy?: string
  ): Promise<void> {
    const { workspaceId, documentId } = parseDocumentTarget(documentName);
    const payload: Record<string, string> = {
      yjs_state: encodePgBytea(state),
    };
    if (lastEditedBy && lastEditedBy !== "anonymous") {
      payload.last_edited_by = lastEditedBy;
    }

    let query = this.client
      .from("documents")
      .update(payload)
      .eq("id", documentId);

    if (workspaceId) {
      query = query.eq("workspace_id", workspaceId);
    }

    const { error } = await query;
    if (error) {
      throw new Error(`Failed to persist document state: ${error.message}`);
    }
  }
}
