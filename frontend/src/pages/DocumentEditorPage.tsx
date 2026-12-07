import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { CollaborativeCodeEditor } from "../components/CollaborativeCodeEditor";
import { useAuth } from "../context/AuthContext";
import {
  fetchMyProfile,
  getWorkspaceDocument,
  updateWorkspaceDocument,
} from "../lib/api";
import type { DocumentLanguage, WorkspaceDocument } from "../types";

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

export function DocumentEditorPage() {
  const { workspaceId, documentId } = useParams<{
    workspaceId: string;
    documentId: string;
  }>();
  const { accessToken, user } = useAuth();

  const [doc, setDoc] = useState<WorkspaceDocument | null>(null);
  const [titleInput, setTitleInput] = useState("");
  const [username, setUsername] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [savingMeta, setSavingMeta] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!accessToken || !workspaceId || !documentId) return;
    setLoading(true);
    setError(null);
    try {
      const [loadedDoc, profile] = await Promise.all([
        getWorkspaceDocument(accessToken, workspaceId, documentId),
        fetchMyProfile(accessToken).catch(() => null),
      ]);
      setDoc(loadedDoc);
      setTitleInput(loadedDoc.title);
      setUsername(
        profile?.username ??
          (user?.email ? user.email.split("@", 1)[0] : "Collaborator")
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to open document.");
    } finally {
      setLoading(false);
    }
  }, [accessToken, documentId, user?.email, workspaceId]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleMetaUpdate = async (
    updates: { title?: string; language?: DocumentLanguage }
  ) => {
    if (!accessToken || !workspaceId || !documentId) return;
    setSavingMeta(true);
    setError(null);
    try {
      const updated = await updateWorkspaceDocument(
        accessToken,
        workspaceId,
        documentId,
        updates
      );
      setDoc(updated);
      setTitleInput(updated.title);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update document.");
    } finally {
      setSavingMeta(false);
    }
  };

  const handleRenameSubmit = (event: FormEvent) => {
    event.preventDefault();
    const cleaned = titleInput.trim();
    if (!cleaned || cleaned === doc?.title) return;
    void handleMetaUpdate({ title: cleaned });
  };

  if (loading) {
    return <p className="text-sm text-slate-400">Opening collaborative editor...</p>;
  }

  if (!doc || !workspaceId || !accessToken || !user) {
    return (
      <div className="space-y-4">
        <div
          role="alert"
          className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-300"
        >
          {error ?? "Document could not be loaded."}
        </div>
        <Link
          to={workspaceId ? `/workspaces/${workspaceId}` : "/workspaces"}
          className="text-sm text-emerald-400 hover:underline"
        >
          ← Back to workspace
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <Link
            to={`/workspaces/${workspaceId}`}
            className="text-xs text-slate-400 hover:text-white"
          >
            ← Back to workspace
          </Link>
          <form onSubmit={handleRenameSubmit} className="flex items-center gap-2">
            <input
              type="text"
              value={titleInput}
              onChange={(e) => setTitleInput(e.target.value)}
              aria-label="Document title"
              maxLength={120}
              className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-lg font-bold text-white focus:border-emerald-500 focus:outline-none"
            />
            {titleInput.trim() !== doc.title && (
              <button
                type="submit"
                disabled={savingMeta}
                className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
              >
                Save name
              </button>
            )}
          </form>
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor="editor-language" className="text-xs text-slate-400">
            Language
          </label>
          <select
            id="editor-language"
            value={doc.language}
            disabled={savingMeta}
            onChange={(e) =>
              void handleMetaUpdate({ language: e.target.value as DocumentLanguage })
            }
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
          >
            {LANGUAGES.map((lang) => (
              <option key={lang} value={lang}>
                {lang}
              </option>
            ))}
          </select>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300"
        >
          {error}
        </div>
      )}

      <CollaborativeCodeEditor
        workspaceId={workspaceId}
        documentId={doc.id}
        language={doc.language}
        accessToken={accessToken}
        currentUserId={user.id}
        currentUsername={username}
      />
    </div>
  );
}
