import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  createWorkspaceDocument,
  deleteWorkspaceDocument,
  listWorkspaceDocuments,
} from "../lib/api";
import type {
  DocumentLanguage,
  WorkspaceDocument,
  WorkspaceRole,
} from "../types";

const LANGUAGES: DocumentLanguage[] = [
  "typescript",
  "javascript",
  "python",
  "json",
  "html",
  "css",
  "markdown",
  "plaintext",
];

interface WorkspaceDocumentsProps {
  workspaceId: string;
  workspaceRole: WorkspaceRole;
  accessToken: string;
  currentUserId: string;
}

export function WorkspaceDocuments({
  workspaceId,
  workspaceRole,
  accessToken,
  currentUserId,
}: WorkspaceDocumentsProps) {
  const [documents, setDocuments] = useState<WorkspaceDocument[]>([]);
  const [title, setTitle] = useState("");
  const [language, setLanguage] = useState<DocumentLanguage>("typescript");
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadDocuments = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await listWorkspaceDocuments(accessToken, workspaceId, "code");
      setDocuments(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load documents.");
    } finally {
      setLoading(false);
    }
  }, [accessToken, workspaceId]);

  useEffect(() => {
    void loadDocuments();
  }, [loadDocuments]);

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    if (!title.trim()) return;
    setError(null);
    setCreating(true);
    try {
      const created = await createWorkspaceDocument(
        accessToken,
        workspaceId,
        title.trim(),
        language
      );
      setDocuments((prev) => [created, ...prev]);
      setTitle("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create document.");
    } finally {
      setCreating(false);
    }
  };

  const handleDelete = async (documentId: string) => {
    setError(null);
    try {
      await deleteWorkspaceDocument(accessToken, workspaceId, documentId);
      setDocuments((prev) => prev.filter((doc) => doc.id !== documentId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete document.");
    }
  };

  return (
    <section className="space-y-4 rounded-xl border border-slate-800 bg-slate-900 p-6">
      <div>
        <h2 className="text-base font-semibold text-white">Code Documents</h2>
        <p className="text-xs text-slate-400">
          Create or open a shared document for real-time collaborative editing.
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300"
        >
          {error}
        </div>
      )}

      <form onSubmit={handleCreate} className="flex flex-col gap-3 sm:flex-row">
        <input
          type="text"
          required
          maxLength={120}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="New file name (e.g. main.ts)"
          aria-label="Document title"
          className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
        />
        <select
          aria-label="Document language"
          value={language}
          onChange={(e) => setLanguage(e.target.value as DocumentLanguage)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        >
          {LANGUAGES.map((lang) => (
            <option key={lang} value={lang}>
              {lang}
            </option>
          ))}
        </select>
        <button
          type="submit"
          disabled={creating || !title.trim()}
          className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
        >
          {creating ? "Creating..." : "New document"}
        </button>
      </form>

      {loading ? (
        <p className="text-xs text-slate-400">Loading documents...</p>
      ) : documents.length === 0 ? (
        <p className="text-sm text-slate-500">
          No code documents yet. Create one above to start collaborating.
        </p>
      ) : (
        <ul className="divide-y divide-slate-800">
          {documents.map((doc) => {
            const canDelete =
              doc.created_by === currentUserId ||
              workspaceRole === "owner" ||
              workspaceRole === "admin";
            return (
              <li
                key={doc.id}
                className="flex flex-col justify-between gap-3 py-3 sm:flex-row sm:items-center"
              >
                <div className="flex items-center gap-3">
                  <Link
                    to={`/workspaces/${workspaceId}/documents/${doc.id}`}
                    className="text-sm font-medium text-emerald-400 hover:underline"
                  >
                    {doc.title}
                  </Link>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] font-mono text-slate-300">
                    {doc.language}
                  </span>
                </div>

                <div className="flex items-center gap-2">
                  <Link
                    to={`/workspaces/${workspaceId}/documents/${doc.id}`}
                    className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:border-emerald-500/50 hover:text-emerald-300"
                  >
                    Open editor
                  </Link>
                  {canDelete && (
                    <button
                      type="button"
                      onClick={() => handleDelete(doc.id)}
                      className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:border-rose-500/40 hover:text-rose-300"
                    >
                      Delete
                    </button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
