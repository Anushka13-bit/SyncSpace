import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useWorkspaceChat } from "../hooks/useWorkspaceChat";
import type { ChatConnectionStatus } from "../types";

interface WorkspaceChatProps {
  workspaceId: string;
  accessToken: string;
  currentUserId: string;
}

function statusLabel(status: ChatConnectionStatus): string {
  switch (status) {
    case "connected":
      return "Live";
    case "connecting":
      return "Connecting";
    case "reconnecting":
      return "Reconnecting";
    default:
      return "Offline";
  }
}

function formatTimestamp(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function WorkspaceChat({
  workspaceId,
  accessToken,
  currentUserId,
}: WorkspaceChatProps) {
  const { messages, status, error, sending, send } = useWorkspaceChat(
    workspaceId,
    accessToken
  );
  const [draft, setDraft] = useState("");
  const scrollerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = scrollerRef.current;
    if (!node) return;
    node.scrollTop = node.scrollHeight;
  }, [messages]);

  const statusColor = useMemo(() => {
    if (status === "connected") return "bg-emerald-400";
    if (status === "reconnecting") return "bg-amber-400";
    return "bg-slate-500";
  }, [status]);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const content = draft.trim();
    if (!content) return;
    setDraft("");
    await send(content);
  };

  return (
    <section className="flex min-h-[28rem] flex-col rounded-xl border border-slate-800 bg-slate-900">
      <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
        <div>
          <h2 className="text-base font-semibold text-white">Workspace Chat</h2>
          <p className="text-xs text-slate-400">
            Messages stay in this workspace and sync live across members.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs text-slate-300">
          <span className={`h-2 w-2 rounded-full ${statusColor}`} aria-hidden="true" />
          <span>{statusLabel(status)}</span>
        </div>
      </div>

      {error && (
        <div role="alert" className="border-b border-rose-500/20 bg-rose-500/10 px-6 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}

      <div ref={scrollerRef} className="flex-1 space-y-3 overflow-y-auto px-6 py-4">
        {messages.length === 0 ? (
          <p className="text-sm text-slate-500">No messages yet. Say hello to the workspace.</p>
        ) : (
          messages.map((message) => {
            const mine =
              message.sender_id === currentUserId || message.id.startsWith("pending:");
            return (
              <article
                key={message.id}
                className={`max-w-[85%] rounded-lg px-3 py-2 ${
                  mine
                    ? "ml-auto bg-emerald-500/15 text-emerald-50"
                    : "bg-slate-800 text-slate-100"
                }`}
              >
                <div className="flex items-baseline justify-between gap-3">
                  <p className="text-xs font-semibold">
                    {mine ? "You" : message.sender_name}
                  </p>
                  <time
                    className="text-[11px] text-slate-400"
                    dateTime={message.created_at}
                  >
                    {formatTimestamp(message.created_at)}
                    {message.id.startsWith("pending:") ? " · sending" : ""}
                  </time>
                </div>
                <p className="mt-1 whitespace-pre-wrap text-sm">{message.content}</p>
              </article>
            );
          })
        )}
      </div>

      <form onSubmit={handleSubmit} className="border-t border-slate-800 p-4">
        <div className="flex gap-3">
          <label className="sr-only" htmlFor="workspace-chat-input">
            Message
          </label>
          <input
            id="workspace-chat-input"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            maxLength={4000}
            placeholder={
              status === "connected"
                ? "Write a message"
                : "Offline — message will send over HTTP if needed"
            }
            className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={sending || !draft.trim()}
            className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Send
          </button>
        </div>
      </form>
    </section>
  );
}
