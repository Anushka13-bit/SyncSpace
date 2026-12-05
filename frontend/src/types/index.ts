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
