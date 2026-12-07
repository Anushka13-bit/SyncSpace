import type { AuthVerifier, CollaboratorContext } from "./server.js";

const UUID_REGEX =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export interface ParsedDocumentTarget {
  workspaceId: string | null;
  documentId: string;
}

export function parseDocumentTarget(documentName: string): ParsedDocumentTarget {
  const prefixed = /^workspace:([^:]+):doc:([^:]+)$/.exec(documentName);
  if (prefixed) {
    const [, workspaceId, documentId] = prefixed;
    if (!UUID_REGEX.test(workspaceId) || !UUID_REGEX.test(documentId)) {
      throw new Error("Invalid collaborative document identifier.");
    }
    return { workspaceId, documentId };
  }

  if (!UUID_REGEX.test(documentName)) {
    throw new Error("Invalid collaborative document identifier.");
  }
  return { workspaceId: null, documentId: documentName };
}

interface FastApiAccessPayload {
  user_id: string;
  username: string;
  avatar_url: string | null;
  workspace_id: string;
  document_id: string;
  role: string;
  can_edit: boolean;
}

export function createFastApiAuthenticator(
  apiUrl: string,
  fetchImpl: typeof fetch = fetch
): AuthVerifier {
  const baseUrl = apiUrl.replace(/\/$/, "");

  return async ({ token, documentName }): Promise<CollaboratorContext> => {
    if (!token || !token.trim()) {
      throw new Error("Authentication token is required.");
    }

    const { workspaceId, documentId } = parseDocumentTarget(documentName);
    const query = workspaceId
      ? `?workspace_id=${encodeURIComponent(workspaceId)}`
      : "";
    const endpoint = `${baseUrl}/api/documents/${encodeURIComponent(documentId)}/access${query}`;

    const response = await fetchImpl(endpoint, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      let detail = "You do not have permission to access this document.";
      try {
        const body = (await response.json()) as { detail?: string };
        if (typeof body?.detail === "string" && body.detail) {
          detail = body.detail;
        }
      } catch {
        // Ignore non-JSON error body
      }
      throw new Error(detail);
    }

    const data = (await response.json()) as FastApiAccessPayload;
    if (!data.can_edit) {
      throw new Error("Write access to this document is denied.");
    }

    return {
      userId: data.user_id,
      username: data.username,
      avatarUrl: data.avatar_url,
      workspaceId: data.workspace_id,
      documentId: data.document_id,
      role: data.role,
    };
  };
}
