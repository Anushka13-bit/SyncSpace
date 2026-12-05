import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import {
  acceptInvitation,
  createWorkspace,
  declineInvitation,
  listMyInvitations,
  listWorkspaces,
} from "../lib/api";
import type { Workspace, WorkspaceInvitation } from "../types";

export function WorkspacesPage() {
  const { accessToken } = useAuth();
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [invitations, setInvitations] = useState<WorkspaceInvitation[]>([]);
  const [newName, setNewName] = useState("");
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const [wsList, invList] = await Promise.all([
        listWorkspaces(accessToken),
        listMyInvitations(accessToken),
      ]);
      setWorkspaces(wsList);
      setInvitations(invList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load workspaces.");
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    if (!accessToken || !newName.trim()) return;
    setError(null);
    setCreating(true);
    try {
      const created = await createWorkspace(accessToken, newName.trim());
      setWorkspaces((prev) => [created, ...prev]);
      setNewName("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create workspace.");
    } finally {
      setCreating(false);
    }
  };

  const handleAccept = async (invitationId: string) => {
    if (!accessToken) return;
    setError(null);
    try {
      await acceptInvitation(accessToken, invitationId);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to accept invitation.");
    }
  };

  const handleDecline = async (invitationId: string) => {
    if (!accessToken) return;
    setError(null);
    try {
      await declineInvitation(accessToken, invitationId);
      setInvitations((prev) => prev.filter((inv) => inv.id !== invitationId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to decline invitation.");
    }
  };

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Workspaces</h1>
          <p className="mt-1 text-sm text-slate-400">
            Create a workspace or open one you belong to.
          </p>
        </div>

        <form onSubmit={handleCreate} className="flex gap-2">
          <input
            type="text"
            required
            maxLength={100}
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="New workspace name"
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={creating}
            className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
          >
            {creating ? "Creating..." : "Create"}
          </button>
        </form>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      {invitations.length > 0 && (
        <section className="space-y-3 rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-5">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-emerald-400">
            Pending Invitations
          </h2>
          <ul className="space-y-2">
            {invitations.map((inv) => (
              <li
                key={inv.id}
                className="flex flex-col justify-between gap-3 rounded-lg border border-slate-800 bg-slate-900 p-4 sm:flex-row sm:items-center"
              >
                <div>
                  <p className="text-sm font-medium text-white">
                    {inv.workspace_name ?? "Workspace"}
                  </p>
                  <p className="text-xs text-slate-400">
                    Invited as <span className="font-medium text-slate-200">{inv.role}</span>
                  </p>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => handleAccept(inv.id)}
                    className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
                  >
                    Accept
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDecline(inv.id)}
                    className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800"
                  >
                    Decline
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {loading ? (
        <p className="text-sm text-slate-400">Loading workspaces...</p>
      ) : workspaces.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 p-10 text-center text-sm text-slate-400">
          You don&apos;t belong to any workspaces yet. Create one above to get started.
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {workspaces.map((ws) => (
            <Link
              key={ws.id}
              to={`/workspaces/${ws.id}`}
              className="group rounded-xl border border-slate-800 bg-slate-900 p-5 transition hover:border-emerald-500/50"
            >
              <div className="flex items-start justify-between gap-2">
                <h2 className="text-base font-semibold text-white group-hover:text-emerald-400">
                  {ws.name}
                </h2>
                <span className="rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 text-xs font-medium capitalize text-slate-300">
                  {ws.role}
                </span>
              </div>
              <p className="mt-3 text-xs text-slate-500">
                Open workspace settings &amp; members →
              </p>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
