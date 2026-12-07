export const COLLAB_WS_URL = (
  import.meta.env.VITE_COLLAB_URL ?? "ws://localhost:1234"
).replace(/\/$/, "");

const CURSOR_PALETTE = [
  "#34d399",
  "#38bdf8",
  "#f472b6",
  "#facc15",
  "#a78bfa",
  "#fb923c",
  "#2dd4bf",
  "#f87171",
];

export function colorForUser(seed: string): string {
  let hash = 0;
  for (let i = 0; i < seed.length; i += 1) {
    hash = (hash * 31 + seed.charCodeAt(i)) >>> 0;
  }
  return CURSOR_PALETTE[hash % CURSOR_PALETTE.length];
}

export interface CollaboratorPresence {
  clientId: number;
  userId: string;
  name: string;
  color: string;
  isSelf: boolean;
}

export type CollabConnectionStatus =
  | "connecting"
  | "connected"
  | "disconnected"
  | "auth_failed";

export function statusBadgeMeta(
  status: CollabConnectionStatus,
  synced: boolean,
  offlineReady: boolean
): { dot: string; label: string } {
  if (status === "auth_failed") {
    return { dot: "bg-rose-400", label: "Access denied" };
  }
  if (status === "connected" && synced) {
    return { dot: "bg-emerald-400", label: "Synced live" };
  }
  if (status === "connected") {
    return { dot: "bg-sky-400", label: "Syncing..." };
  }
  if (status === "connecting") {
    return { dot: "bg-amber-400", label: "Connecting..." };
  }
  return {
    dot: "bg-amber-400",
    label: offlineReady
      ? "Offline (edits saved locally)"
      : "Disconnected (reconnecting...)",
  };
}
