import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  createWorkspaceNote,
  deleteWorkspaceNote,
  listWorkspaceNotes,
} from "../lib/api";
import type { WorkspaceDocument, WorkspaceRole } from "../types";

interface WorkspaceNotesProps {
  workspaceId: string;
  workspaceRole: WorkspaceRole;
  accessToken: string;
  currentUserId: string;
}

function formatActivity(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function WorkspaceNotes({
  workspaceId,
  workspaceRole,
  accessToken,
  currentUserId,
}: WorkspaceNotesProps) {
  const [notes, setNotes] = useState<WorkspaceDocument[]>([]);
  const [title, setTitle] = useState("");
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadNotes = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await listWorkspaceNotes(accessToken, workspaceId);
      setNotes(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load notes.");
    } finally {
      setLoading(false);
    }
  }, [accessToken, workspaceId]);

  useEffect(() => {
    void loadNotes();
  }, [loadNotes]);

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    if (!title.trim()) return;
    setError(null);
    setCreating(true);
    try {
      const created = await createWorkspaceNote(
        accessToken,
        workspaceId,
        title.trim()
      );
      setNotes((prev) => [created, ...prev]);
      setTitle("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create note.");
    } finally {
      setCreating(false);
    }
  };

  const handleDelete = async (noteId: string) => {
    setError(null);
    try {
      await deleteWorkspaceNote(accessToken, workspaceId, noteId);
      setNotes((prev) => prev.filter((note) => note.id !== noteId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete note.");
    }
  };

  return (
    <section className="space-y-4 rounded-xl border border-slate-800 bg-slate-900 p-6">
      <div>
        <h2 className="text-base font-semibold text-white">Collaborative Notes</h2>
        <p className="text-xs text-slate-400">
          Create shared rich-text notes with headings, lists, formatting, and links.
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
          placeholder="New note title (e.g. Architecture Notes)"
          aria-label="Note title"
          className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
        />
        <button
          type="submit"
          disabled={creating || !title.trim()}
          className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
        >
          {creating ? "Creating..." : "New note"}
        </button>
      </form>

      {loading ? (
        <p className="text-xs text-slate-400">Loading notes...</p>
      ) : notes.length === 0 ? (
        <p className="text-sm text-slate-500">
          No collaborative notes yet. Create one above to start writing together.
        </p>
      ) : (
        <ul className="divide-y divide-slate-800">
          {notes.map((note) => {
            const canDelete =
              note.created_by === currentUserId ||
              workspaceRole === "owner" ||
              workspaceRole === "admin";
            const actor =
              note.last_edited_by_username ?? note.created_by_username ?? "member";
            return (
              <li
                key={note.id}
                className="flex flex-col justify-between gap-3 py-3 sm:flex-row sm:items-center"
              >
                <div>
                  <Link
                    to={`/workspaces/${workspaceId}/notes/${note.id}`}
                    className="text-sm font-medium text-emerald-400 hover:underline"
                  >
                    {note.title}
                  </Link>
                  <p className="mt-0.5 text-xs text-slate-400">
                    Last activity {formatActivity(note.updated_at)} · by {actor}
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  <Link
                    to={`/workspaces/${workspaceId}/notes/${note.id}`}
                    className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:border-emerald-500/50 hover:text-emerald-300"
                  >
                    Open note
                  </Link>
                  {canDelete && (
                    <button
                      type="button"
                      onClick={() => handleDelete(note.id)}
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
