import type {
  AssignableRole,
  UserProfile,
  Workspace,
  WorkspaceInvitation,
  WorkspaceMember,
} from "../types";

const API_BASE_URL = (import.meta.env.VITE_API_URL ?? "http://localhost:8000").replace(
  /\/$/,
  ""
);

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function apiFetch<T>(
  path: string,
  accessToken: string,
  init: RequestInit = {}
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${accessToken}`);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
  });

  if (response.status === 204) {
    return undefined as T;
  }

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      data && typeof data === "object" && "detail" in data
        ? typeof data.detail === "string"
          ? data.detail
          : Array.isArray(data.detail) && data.detail[0]?.msg
            ? String(data.detail[0].msg)
            : "Request failed."
        : `Request failed with status ${response.status}.`;
    throw new ApiError(detail, response.status);
  }

  return data as T;
}

// Profiles
export const fetchMyProfile = (token: string) =>
  apiFetch<UserProfile>("/api/profiles/me", token);

export const updateMyProfile = (
  token: string,
  payload: { username?: string; avatar_url?: string | null }
) =>
  apiFetch<UserProfile>("/api/profiles/me", token, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

// Workspaces
export const listWorkspaces = (token: string) =>
  apiFetch<Workspace[]>("/api/workspaces", token);

export const createWorkspace = (token: string, name: string) =>
  apiFetch<Workspace>("/api/workspaces", token, {
    method: "POST",
    body: JSON.stringify({ name }),
  });

export const getWorkspace = (token: string, workspaceId: string) =>
  apiFetch<Workspace>(`/api/workspaces/${workspaceId}`, token);

export const renameWorkspace = (
  token: string,
  workspaceId: string,
  name: string
) =>
  apiFetch<Workspace>(`/api/workspaces/${workspaceId}`, token, {
    method: "PATCH",
    body: JSON.stringify({ name }),
  });

export const deleteWorkspace = (token: string, workspaceId: string) =>
  apiFetch<void>(`/api/workspaces/${workspaceId}`, token, {
    method: "DELETE",
  });

// Members
export const listWorkspaceMembers = (token: string, workspaceId: string) =>
  apiFetch<WorkspaceMember[]>(`/api/workspaces/${workspaceId}/members`, token);

export const updateMemberRole = (
  token: string,
  workspaceId: string,
  memberUserId: string,
  role: AssignableRole
) =>
  apiFetch<WorkspaceMember>(
    `/api/workspaces/${workspaceId}/members/${memberUserId}`,
    token,
    {
      method: "PATCH",
      body: JSON.stringify({ role }),
    }
  );

export const removeWorkspaceMember = (
  token: string,
  workspaceId: string,
  memberUserId: string
) =>
  apiFetch<void>(
    `/api/workspaces/${workspaceId}/members/${memberUserId}`,
    token,
    { method: "DELETE" }
  );

// Invitations
export const listMyInvitations = (token: string) =>
  apiFetch<WorkspaceInvitation[]>("/api/invitations/me", token);

export const acceptInvitation = (token: string, invitationId: string) =>
  apiFetch<WorkspaceInvitation>(`/api/invitations/${invitationId}/accept`, token, {
    method: "POST",
  });

export const declineInvitation = (token: string, invitationId: string) =>
  apiFetch<WorkspaceInvitation>(`/api/invitations/${invitationId}/decline`, token, {
    method: "POST",
  });

export const listWorkspaceInvitations = (token: string, workspaceId: string) =>
  apiFetch<WorkspaceInvitation[]>(
    `/api/workspaces/${workspaceId}/invitations`,
    token
  );

export const createWorkspaceInvitation = (
  token: string,
  workspaceId: string,
  email: string,
  role: AssignableRole
) =>
  apiFetch<WorkspaceInvitation>(
    `/api/workspaces/${workspaceId}/invitations`,
    token,
    {
      method: "POST",
      body: JSON.stringify({ email, role }),
    }
  );

export const revokeWorkspaceInvitation = (
  token: string,
  workspaceId: string,
  invitationId: string
) =>
  apiFetch<WorkspaceInvitation>(
    `/api/workspaces/${workspaceId}/invitations/${invitationId}`,
    token,
    { method: "DELETE" }
  );
