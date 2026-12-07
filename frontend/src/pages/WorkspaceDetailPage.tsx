import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import {
  createWorkspaceInvitation,
  deleteWorkspace,
  getWorkspace,
  listWorkspaceInvitations,
  listWorkspaceMembers,
  removeWorkspaceMember,
  renameWorkspace,
  revokeWorkspaceInvitation,
  updateMemberRole,
} from "../lib/api";
import { WorkspaceChat } from "../components/WorkspaceChat";
import { WorkspaceDocuments } from "../components/WorkspaceDocuments";
import { WorkspaceKanbanBoard } from "../components/WorkspaceKanbanBoard";
import { WorkspaceNotes } from "../components/WorkspaceNotes";
import type {
  AssignableRole,
  Workspace,
  WorkspaceInvitation,
  WorkspaceMember,
} from "../types";

export function WorkspaceDetailPage() {
  const { workspaceId } = useParams<{ workspaceId: string }>();
  const { accessToken, user } = useAuth();
  const navigate = useNavigate();

  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [members, setMembers] = useState<WorkspaceMember[]>([]);
  const [invitations, setInvitations] = useState<WorkspaceInvitation[]>([]);
  const [renameValue, setRenameValue] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<AssignableRole>("member");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    if (!accessToken || !workspaceId) return;
    setLoading(true);
    setError(null);
    try {
      const [ws, memberList] = await Promise.all([
        getWorkspace(accessToken, workspaceId),
        listWorkspaceMembers(accessToken, workspaceId),
      ]);
      setWorkspace(ws);
      setRenameValue(ws.name);
      setMembers(memberList);

      if (ws.role === "owner" || ws.role === "admin") {
        const invList = await listWorkspaceInvitations(accessToken, workspaceId);
        setInvitations(invList);
      } else {
        setInvitations([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load workspace.");
    } finally {
      setLoading(false);
    }
  }, [accessToken, workspaceId]);

  useEffect(() => {
    loadWorkspace();
  }, [loadWorkspace]);

  const canManageWorkspace =
    workspace?.role === "owner" || workspace?.role === "admin";
  const isOwner = workspace?.role === "owner";

  const handleRename = async (event: FormEvent) => {
    event.preventDefault();
    if (!accessToken || !workspaceId || !renameValue.trim()) return;
    setError(null);
    setNotice(null);
    try {
      const updated = await renameWorkspace(
        accessToken,
        workspaceId,
        renameValue.trim()
      );
      setWorkspace(updated);
      setNotice("Workspace renamed.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to rename workspace.");
    }
  };

  const handleDelete = async () => {
    if (!accessToken || !workspaceId) return;
    setError(null);
    try {
      await deleteWorkspace(accessToken, workspaceId);
      navigate("/workspaces", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete workspace.");
    }
  };

  const handleInvite = async (event: FormEvent) => {
    event.preventDefault();
    if (!accessToken || !workspaceId || !inviteEmail.trim()) return;
    setError(null);
    setNotice(null);
    try {
      const created = await createWorkspaceInvitation(
        accessToken,
        workspaceId,
        inviteEmail.trim(),
        inviteRole
      );
      setInvitations((prev) => [created, ...prev]);
      setInviteEmail("");
      setNotice(`Invitation sent to ${created.invitee_email}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send invitation.");
    }
  };

  const handleRevokeInvite = async (invitationId: string) => {
    if (!accessToken || !workspaceId) return;
    setError(null);
    try {
      const updated = await revokeWorkspaceInvitation(
        accessToken,
        workspaceId,
        invitationId
      );
      setInvitations((prev) =>
        prev.map((inv) => (inv.id === invitationId ? updated : inv))
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke invitation.");
    }
  };

  const handleRoleChange = async (memberUserId: string, role: AssignableRole) => {
    if (!accessToken || !workspaceId) return;
    setError(null);
    try {
      const updated = await updateMemberRole(
        accessToken,
        workspaceId,
        memberUserId,
        role
      );
      setMembers((prev) =>
        prev.map((m) => (m.user_id === memberUserId ? updated : m))
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update role.");
    }
  };

  const handleRemoveMember = async (memberUserId: string) => {
    if (!accessToken || !workspaceId) return;
    setError(null);
    try {
      await removeWorkspaceMember(accessToken, workspaceId, memberUserId);
      if (memberUserId === user?.id) {
        navigate("/workspaces", { replace: true });
        return;
      }
      setMembers((prev) => prev.filter((m) => m.user_id !== memberUserId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove member.");
    }
  };

  if (loading) {
    return <p className="text-sm text-slate-400">Loading workspace...</p>;
  }

  if (!workspace) {
    return (
      <div className="space-y-4">
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-300">
          {error ?? "Workspace could not be loaded."}
        </div>
        <Link to="/workspaces" className="text-sm text-emerald-400 hover:underline">
          ← Back to workspaces
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link to="/workspaces" className="text-xs text-slate-400 hover:text-white">
            ← All workspaces
          </Link>
          <div className="mt-1 flex items-center gap-3">
            <h1 className="text-2xl font-bold text-white">{workspace.name}</h1>
            <span className="rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 text-xs font-medium capitalize text-emerald-400">
              {workspace.role}
            </span>
          </div>
        </div>

        {isOwner && (
          <button
            type="button"
            onClick={handleDelete}
            className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs font-semibold text-rose-300 hover:bg-rose-500/20"
          >
            Delete workspace
          </button>
        )}
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-300">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-sm text-emerald-300">
          {notice}
        </div>
      )}

      {canManageWorkspace && (
        <section className="rounded-xl border border-slate-800 bg-slate-900 p-6">
          <h2 className="text-base font-semibold text-white">Workspace Settings</h2>
          <form onSubmit={handleRename} className="mt-4 flex flex-col gap-3 sm:flex-row">
            <input
              type="text"
              required
              maxLength={100}
              value={renameValue}
              onChange={(e) => setRenameValue(e.target.value)}
              aria-label="Workspace name"
              className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
            />
            <button
              type="submit"
              className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400"
            >
              Rename workspace
            </button>
          </form>
        </section>
      )}

      {accessToken && user && (
        <WorkspaceDocuments
          workspaceId={workspace.id}
          workspaceRole={workspace.role}
          accessToken={accessToken}
          currentUserId={user.id}
        />
      )}

      {accessToken && user && (
        <WorkspaceNotes
          workspaceId={workspace.id}
          workspaceRole={workspace.role}
          accessToken={accessToken}
          currentUserId={user.id}
        />
      )}

      {accessToken && user && (
        <WorkspaceKanbanBoard
          workspaceId={workspace.id}
          workspaceRole={workspace.role}
          accessToken={accessToken}
          currentUserId={user.id}
          members={members}
        />
      )}

      {accessToken && user && (
        <WorkspaceChat
          workspaceId={workspace.id}
          accessToken={accessToken}
          currentUserId={user.id}
        />
      )}

      <section className="rounded-xl border border-slate-800 bg-slate-900 p-6">
        <h2 className="text-base font-semibold text-white">Members ({members.length})</h2>
        <ul className="mt-4 divide-y divide-slate-800">
          {members.map((member) => {
            const isSelf = member.user_id === user?.id;
            const canRemove =
              member.role !== "owner" &&
              (isSelf ||
                isOwner ||
                (workspace.role === "admin" && member.role === "member"));

            return (
              <li
                key={member.id}
                className="flex flex-col justify-between gap-3 py-3 sm:flex-row sm:items-center"
              >
                <div>
                  <p className="text-sm font-medium text-white">
                    {member.username} {isSelf ? "(You)" : ""}
                  </p>
                  <p className="text-xs capitalize text-slate-400">{member.role}</p>
                </div>

                <div className="flex items-center gap-2">
                  {isOwner && member.role !== "owner" && (
                    <select
                      aria-label={`Role for ${member.username}`}
                      value={member.role}
                      onChange={(e) =>
                        handleRoleChange(member.user_id, e.target.value as AssignableRole)
                      }
                      className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                    >
                      <option value="member">member</option>
                      <option value="admin">admin</option>
                    </select>
                  )}

                  {canRemove && (
                    <button
                      type="button"
                      onClick={() => handleRemoveMember(member.user_id)}
                      className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:border-rose-500/40 hover:text-rose-300"
                    >
                      {isSelf ? "Leave" : "Remove"}
                    </button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      </section>

      {canManageWorkspace && (
        <section className="space-y-4 rounded-xl border border-slate-800 bg-slate-900 p-6">
          <h2 className="text-base font-semibold text-white">Invite Collaborators</h2>
          <form onSubmit={handleInvite} className="flex flex-col gap-3 sm:flex-row">
            <input
              type="email"
              required
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              placeholder="teammate@example.com"
              className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
            />
            <select
              aria-label="Invited role"
              value={inviteRole}
              onChange={(e) => setInviteRole(e.target.value as AssignableRole)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            >
              <option value="member">member</option>
              <option value="admin">admin</option>
            </select>
            <button
              type="submit"
              className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400"
            >
              Send invite
            </button>
          </form>

          {invitations.length > 0 && (
            <ul className="divide-y divide-slate-800 pt-2">
              {invitations.map((inv) => (
                <li
                  key={inv.id}
                  className="flex items-center justify-between gap-3 py-2.5 text-sm"
                >
                  <div>
                    <span className="text-white">{inv.invitee_email}</span>
                    <span className="ml-2 text-xs capitalize text-slate-400">
                      ({inv.role} · {inv.status})
                    </span>
                  </div>
                  {inv.status === "pending" && (
                    <button
                      type="button"
                      onClick={() => handleRevokeInvite(inv.id)}
                      className="rounded-lg border border-slate-700 px-3 py-1 text-xs text-slate-300 hover:bg-slate-800"
                    >
                      Revoke
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
