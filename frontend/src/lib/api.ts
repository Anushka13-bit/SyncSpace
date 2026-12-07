import type {
  AssignableRole,
  ChatMessage,
  DocumentLanguage,
  DocumentType,
  NotificationListResponse,
  TaskActivity,
  TaskPriority,
  TaskStatus,
  UserNotification,
  UserProfile,
  Workspace,
  WorkspaceDocument,
  WorkspaceInvitation,
  WorkspaceMember,
  WorkspaceTask,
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

export const listChatMessages = (
  token: string,
  workspaceId: string,
  params: { limit?: number; afterId?: string; beforeId?: string } = {}
) => {
  const search = new URLSearchParams();
  if (params.limit) search.set("limit", String(params.limit));
  if (params.afterId) search.set("after_id", params.afterId);
  if (params.beforeId) search.set("before_id", params.beforeId);
  const suffix = search.toString() ? `?${search.toString()}` : "";
  return apiFetch<ChatMessage[]>(
    `/api/workspaces/${workspaceId}/messages${suffix}`,
    token
  );
};

export const sendChatMessage = (
  token: string,
  workspaceId: string,
  content: string,
  clientMessageId: string
) =>
  apiFetch<ChatMessage>(`/api/workspaces/${workspaceId}/messages`, token, {
    method: "POST",
    body: JSON.stringify({
      content,
      client_message_id: clientMessageId,
    }),
  });

export function workspaceChatSocketUrl(
  workspaceId: string,
  accessToken: string,
  afterId?: string | null
): string {
  const wsBase = API_BASE_URL.replace(/^http/i, "ws");
  const params = new URLSearchParams({ token: accessToken });
  if (afterId) params.set("after_id", afterId);
  return `${wsBase}/ws/workspaces/${workspaceId}/chat?${params.toString()}`;
}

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

// Documents & Notes
export const listWorkspaceDocuments = (
  token: string,
  workspaceId: string,
  docType?: DocumentType
) => {
  const suffix = docType ? `?doc_type=${encodeURIComponent(docType)}` : "";
  return apiFetch<WorkspaceDocument[]>(
    `/api/workspaces/${workspaceId}/documents${suffix}`,
    token
  );
};

export const createWorkspaceDocument = (
  token: string,
  workspaceId: string,
  title: string,
  language: DocumentLanguage,
  docType: DocumentType = "code"
) =>
  apiFetch<WorkspaceDocument>(`/api/workspaces/${workspaceId}/documents`, token, {
    method: "POST",
    body: JSON.stringify({ title, language, doc_type: docType }),
  });

export const getWorkspaceDocument = (
  token: string,
  workspaceId: string,
  documentId: string
) =>
  apiFetch<WorkspaceDocument>(
    `/api/workspaces/${workspaceId}/documents/${documentId}`,
    token
  );

export const updateWorkspaceDocument = (
  token: string,
  workspaceId: string,
  documentId: string,
  payload: { title?: string; language?: DocumentLanguage }
) =>
  apiFetch<WorkspaceDocument>(
    `/api/workspaces/${workspaceId}/documents/${documentId}`,
    token,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    }
  );

export const deleteWorkspaceDocument = (
  token: string,
  workspaceId: string,
  documentId: string
) =>
  apiFetch<void>(
    `/api/workspaces/${workspaceId}/documents/${documentId}`,
    token,
    { method: "DELETE" }
  );

// Workspace Notes
export const listWorkspaceNotes = (token: string, workspaceId: string) =>
  apiFetch<WorkspaceDocument[]>(`/api/workspaces/${workspaceId}/notes`, token);

export const createWorkspaceNote = (
  token: string,
  workspaceId: string,
  title: string
) =>
  apiFetch<WorkspaceDocument>(`/api/workspaces/${workspaceId}/notes`, token, {
    method: "POST",
    body: JSON.stringify({ title }),
  });

export const getWorkspaceNote = (
  token: string,
  workspaceId: string,
  noteId: string
) =>
  apiFetch<WorkspaceDocument>(
    `/api/workspaces/${workspaceId}/notes/${noteId}`,
    token
  );

export const renameWorkspaceNote = (
  token: string,
  workspaceId: string,
  noteId: string,
  title: string
) =>
  apiFetch<WorkspaceDocument>(
    `/api/workspaces/${workspaceId}/notes/${noteId}`,
    token,
    {
      method: "PATCH",
      body: JSON.stringify({ title }),
    }
  );

export const deleteWorkspaceNote = (
  token: string,
  workspaceId: string,
  noteId: string
) =>
  apiFetch<void>(
    `/api/workspaces/${workspaceId}/notes/${noteId}`,
    token,
    { method: "DELETE" }
  );

// Notifications
export const listNotifications = (
  token: string,
  params: { unreadOnly?: boolean; limit?: number } = {}
) => {
  const search = new URLSearchParams();
  if (params.unreadOnly) search.set("unread_only", "true");
  if (params.limit) search.set("limit", String(params.limit));
  const suffix = search.toString() ? `?${search.toString()}` : "";
  return apiFetch<NotificationListResponse>(`/api/notifications${suffix}`, token);
};

export const markNotificationRead = (token: string, notificationId: string) =>
  apiFetch<UserNotification>(`/api/notifications/${notificationId}/read`, token, {
    method: "PATCH",
  });

export const markAllNotificationsRead = (token: string) =>
  apiFetch<NotificationListResponse>("/api/notifications/read-all", token, {
    method: "POST",
  });

export function notificationsSocketUrl(accessToken: string): string {
  const wsBase = API_BASE_URL.replace(/^http/i, "ws");
  const params = new URLSearchParams({ token: accessToken });
  return `${wsBase}/ws/notifications?${params.toString()}`;
}

// Tasks
export const listWorkspaceTasks = (token: string, workspaceId: string) =>
  apiFetch<WorkspaceTask[]>(`/api/workspaces/${workspaceId}/tasks`, token);

export const createWorkspaceTask = (
  token: string,
  workspaceId: string,
  payload: {
    title: string;
    description?: string;
    status?: TaskStatus;
    priority?: TaskPriority;
    due_date?: string | null;
    assignee_id?: string | null;
  }
) =>
  apiFetch<WorkspaceTask>(`/api/workspaces/${workspaceId}/tasks`, token, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const updateWorkspaceTask = (
  token: string,
  workspaceId: string,
  taskId: string,
  payload: {
    title?: string;
    description?: string;
    status?: TaskStatus;
    priority?: TaskPriority;
    position?: number;
    due_date?: string | null;
    assignee_id?: string | null;
  }
) =>
  apiFetch<WorkspaceTask>(
    `/api/workspaces/${workspaceId}/tasks/${taskId}`,
    token,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    }
  );

export const deleteWorkspaceTask = (
  token: string,
  workspaceId: string,
  taskId: string
) =>
  apiFetch<void>(`/api/workspaces/${workspaceId}/tasks/${taskId}`, token, {
    method: "DELETE",
  });

export const listTaskActivities = (
  token: string,
  workspaceId: string,
  taskId: string
) =>
  apiFetch<TaskActivity[]>(
    `/api/workspaces/${workspaceId}/tasks/${taskId}/activities`,
    token
  );

export function workspaceTasksSocketUrl(
  workspaceId: string,
  accessToken: string
): string {
  const wsBase = API_BASE_URL.replace(/^http/i, "ws");
  const params = new URLSearchParams({ token: accessToken });
  return `${wsBase}/ws/workspaces/${workspaceId}/tasks?${params.toString()}`;
}
