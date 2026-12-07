export type WorkspaceRole = "owner" | "admin" | "member";
export type AssignableRole = "admin" | "member";
export type InvitationStatus = "pending" | "accepted" | "declined" | "revoked";

export interface UserProfile {
  id: string;
  email: string | null;
  username: string;
  avatar_url: string | null;
  created_at: string;
  updated_at: string;
}

export interface Workspace {
  id: string;
  name: string;
  owner_id: string;
  role: WorkspaceRole;
  created_at: string;
  updated_at: string;
}

export interface WorkspaceMember {
  id: string;
  workspace_id: string;
  user_id: string;
  role: WorkspaceRole;
  joined_at: string;
  username: string;
  avatar_url: string | null;
}

export interface ChatMessage {
  id: string;
  workspace_id: string;
  sender_id: string;
  sender_name: string;
  client_message_id: string | null;
  content: string;
  created_at: string;
}

export type ChatConnectionStatus =
  | "connecting"
  | "connected"
  | "reconnecting"
  | "disconnected";

export interface WorkspaceInvitation {
  id: string;
  workspace_id: string;
  workspace_name: string | null;
  invited_by: string;
  invitee_email: string;
  role: AssignableRole;
  status: InvitationStatus;
  created_at: string;
  updated_at: string;
}

export type DocumentType = "code" | "note";

export type DocumentLanguage =
  | "typescript"
  | "javascript"
  | "python"
  | "json"
  | "html"
  | "css"
  | "markdown"
  | "plaintext";

export interface WorkspaceDocument {
  id: string;
  workspace_id: string;
  title: string;
  doc_type: DocumentType;
  language: DocumentLanguage;
  created_by: string;
  created_by_username?: string | null;
  last_edited_by?: string | null;
  last_edited_by_username?: string | null;
  created_at: string;
  updated_at: string;
}

export type NotificationType =
  | "workspace_invitation"
  | "task_assigned"
  | "workspace_message"
  | "workspace_activity";

export interface UserNotification {
  id: string;
  recipient_id: string;
  workspace_id: string | null;
  actor_id: string | null;
  actor_username: string | null;
  type: NotificationType;
  title: string;
  body: string;
  metadata: Record<string, unknown>;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export interface NotificationListResponse {
  items: UserNotification[];
  unread_count: number;
}

export type TaskStatus = "todo" | "in_progress" | "completed";
export type TaskPriority = "low" | "medium" | "high" | "urgent";
export type TaskActivityAction =
  | "created"
  | "updated"
  | "moved"
  | "assigned"
  | "unassigned";

export interface WorkspaceTask {
  id: string;
  workspace_id: string;
  title: string;
  description: string;
  status: TaskStatus;
  priority: TaskPriority;
  position: number;
  due_date: string | null;
  assignee_id: string | null;
  assignee_username: string | null;
  created_by: string;
  created_at: string;
  updated_at: string;
}

export interface TaskActivity {
  id: string;
  task_id: string;
  workspace_id: string;
  actor_id: string;
  actor_username: string | null;
  action: TaskActivityAction;
  details: Record<string, unknown>;
  created_at: string;
}
