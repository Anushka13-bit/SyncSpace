import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { CollaborativeNoteEditor } from "../components/CollaborativeNoteEditor";
import { useAuth } from "../context/AuthContext";
import {
  fetchMyProfile,
  getWorkspaceNote,
  renameWorkspaceNote,
} from "../lib/api";
import type { WorkspaceDocument } from "../types";

function formatDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString();
}

export function NoteEditorPage() {
  const { workspaceId, noteId } = useParams<{
    workspaceId: string;
    noteId: string;
  }>();
  const { accessToken, user } = useAuth();

  const [note, setNote] = useState<WorkspaceDocument | null>(null);
  const [titleInput, setTitleInput] = useState("");
  const [username, setUsername] = useState("");
  const [loading, setLoading] = useState(true);
  const [savingTitle, setSavingTitle] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!accessToken || !workspaceId || !noteId) return;
    setLoading(true);
    setError(null);
    try {
      const [loadedNote, profile] = await Promise.all([
        getWorkspaceNote(accessToken, workspaceId, noteId),
        fetchMyProfile(accessToken).catch(() => null),
      ]);
      setNote(loadedNote);
      setTitleInput(loadedNote.title);
      setUsername(
        profile?.username ??
          (user?.email ? user.email.split("@", 1)[0] : "Collaborator")
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to open note.");
    } finally {
      setLoading(false);
    }
  }, [accessToken, noteId, user?.email, workspaceId]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleRenameSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const cleaned = titleInput.trim();
    if (!accessToken || !workspaceId || !noteId || !cleaned || cleaned === note?.title) {
      return;
    }
    setSavingTitle(true);
    setError(null);
    try {
      const updated = await renameWorkspaceNote(
        accessToken,
        workspaceId,
        noteId,
        cleaned
      );
      setNote(updated);
      setTitleInput(updated.title);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to rename note.");
    } finally {
      setSavingTitle(false);
    }
  };

  if (loading) {
    return <p className="text-sm text-slate-400">Opening collaborative note...</p>;
  }

  if (!note || !workspaceId || !accessToken || !user) {
    return (
      <div className="space-y-4">
        <div
          role="alert"
          className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-300"
        >
          {error ?? "Note could not be loaded."}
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
      <div className="flex flex-wrap items-start justify-between gap-4">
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
              aria-label="Note title"
              maxLength={120}
              className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-lg font-bold text-white focus:border-emerald-500 focus:outline-none"
            />
            {titleInput.trim() !== note.title && (
              <button
                type="submit"
                disabled={savingTitle}
                className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
              >
                Save title
              </button>
            )}
          </form>
        </div>

        <aside
          aria-label="Document information"
          className="rounded-lg border border-slate-800 bg-slate-900 px-4 py-2.5 text-xs text-slate-300"
        >
          <p>
            <span className="text-slate-500">Created by:</span>{" "}
            {note.created_by_username ?? "Workspace member"} on{" "}
            {formatDateTime(note.created_at)}
          </p>
          <p className="mt-0.5">
            <span className="text-slate-500">Last activity:</span>{" "}
            {formatDateTime(note.updated_at)}
            {note.last_edited_by_username
              ? ` by ${note.last_edited_by_username}`
              : ""}
          </p>
        </aside>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300"
        >
          {error}
        </div>
      )}

      <CollaborativeNoteEditor
        workspaceId={workspaceId}
        noteId={note.id}
        accessToken={accessToken}
        currentUserId={user.id}
        currentUsername={username}
      />
    </div>
  );
}
