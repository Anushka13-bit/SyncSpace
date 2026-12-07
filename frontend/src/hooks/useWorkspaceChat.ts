import { useCallback, useEffect, useRef, useState } from "react";
import {
  listChatMessages,
  sendChatMessage,
  workspaceChatSocketUrl,
} from "../lib/api";
import type { ChatConnectionStatus, ChatMessage } from "../types";

const PING_INTERVAL_MS = 20000;
const PONG_TIMEOUT_MS = 10000;
const MAX_BACKOFF_MS = 15000;

type InboundFrame =
  | { type: "chat.ready"; messages: ChatMessage[] }
  | { type: "chat.message"; message: ChatMessage }
  | { type: "chat.ack"; message: ChatMessage }
  | { type: "pong" }
  | { type: "error"; detail: string };

function mergeMessages(current: ChatMessage[], incoming: ChatMessage[]): ChatMessage[] {
  const byId = new Map<string, ChatMessage>();

  const upsert = (message: ChatMessage | null | undefined) => {
    if (!message?.id || !message.created_at) return;
    if (message.client_message_id) {
      const pendingId = `pending:${message.client_message_id}`;
      byId.delete(pendingId);
      for (const [key, existing] of [...byId.entries()]) {
        if (existing.client_message_id === message.client_message_id) {
          byId.delete(key);
        }
      }
    }
    byId.set(message.id, message);
  };

  current.forEach(upsert);
  incoming.forEach(upsert);

  return [...byId.values()].sort((a, b) => {
    const time = a.created_at.localeCompare(b.created_at);
    return time !== 0 ? time : a.id.localeCompare(b.id);
  });
}

export function useWorkspaceChat(workspaceId: string | undefined, accessToken: string | null) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [status, setStatus] = useState<ChatConnectionStatus>("disconnected");
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  const socketRef = useRef<WebSocket | null>(null);
  const messagesRef = useRef<ChatMessage[]>([]);
  const pendingRef = useRef<Map<string, string>>(new Map());
  const backoffRef = useRef(1000);
  const reconnectTimerRef = useRef<number | null>(null);
  const pingTimerRef = useRef<number | null>(null);
  const pongTimerRef = useRef<number | null>(null);
  const stoppedRef = useRef(false);
  const generationRef = useRef(0);

  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  const clearTimers = useCallback(() => {
    if (reconnectTimerRef.current !== null) {
      window.clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
    if (pingTimerRef.current !== null) {
      window.clearInterval(pingTimerRef.current);
      pingTimerRef.current = null;
    }
    if (pongTimerRef.current !== null) {
      window.clearTimeout(pongTimerRef.current);
      pongTimerRef.current = null;
    }
  }, []);

  const ingest = useCallback((incoming: ChatMessage[]) => {
    setMessages((current) => mergeMessages(current, incoming));
  }, []);

  const lastPersistedId = useCallback(() => {
    const persisted = messagesRef.current.filter((item) => !item.id.startsWith("pending:"));
    return persisted.at(-1)?.id ?? null;
  }, []);

  const connect = useCallback(() => {
    if (!workspaceId || !accessToken || stoppedRef.current) return;
    generationRef.current += 1;
    const generation = generationRef.current;
    socketRef.current?.close();

    setStatus((current) => (current === "disconnected" ? "connecting" : "reconnecting"));
    const socket = new WebSocket(
      workspaceChatSocketUrl(workspaceId, accessToken, lastPersistedId())
    );
    socketRef.current = socket;

    socket.onopen = () => {
      if (generation !== generationRef.current) return;
      backoffRef.current = 1000;
      setStatus("connected");
      setError(null);
      pingTimerRef.current = window.setInterval(() => {
        if (socket.readyState !== 1) return;
        socket.send(JSON.stringify({ type: "ping" }));
        if (pongTimerRef.current !== null) {
          window.clearTimeout(pongTimerRef.current);
        }
        pongTimerRef.current = window.setTimeout(() => {
          socket.close();
        }, PONG_TIMEOUT_MS);
      }, PING_INTERVAL_MS);
    };

    socket.onmessage = (event) => {
      let frame: InboundFrame;
      try {
        frame = JSON.parse(event.data) as InboundFrame;
      } catch {
        return;
      }

      if (frame.type === "pong") {
        if (pongTimerRef.current !== null) {
          window.clearTimeout(pongTimerRef.current);
          pongTimerRef.current = null;
        }
        return;
      }
      if (frame.type === "error") {
        setError(frame.detail);
        return;
      }
      if (frame.type === "chat.ready") {
        ingest(frame.messages ?? []);
        return;
      }
      if (frame.type === "chat.message" || frame.type === "chat.ack") {
        ingest([frame.message]);
        if (frame.message.client_message_id) {
          pendingRef.current.delete(frame.message.client_message_id);
        }
      }
    };

    socket.onerror = () => {
      setError("Chat connection failed. Retrying…");
    };

    socket.onclose = (event) => {
      if (generation !== generationRef.current) return;
      clearTimers();
      if (socketRef.current === socket) {
        socketRef.current = null;
      }
      if (
        stoppedRef.current ||
        event.code === 1008 ||
        event.code === 4001 ||
        event.code === 4003
      ) {
        setStatus("disconnected");
        return;
      }
      setStatus("reconnecting");
      const delay = backoffRef.current;
      backoffRef.current = Math.min(backoffRef.current * 2, MAX_BACKOFF_MS);
      reconnectTimerRef.current = window.setTimeout(() => {
        connect();
      }, delay);
    };
  }, [accessToken, clearTimers, ingest, lastPersistedId, workspaceId]);

  useEffect(() => {
    stoppedRef.current = false;
    if (!workspaceId || !accessToken) return;

    let cancelled = false;

    const bootstrap = async () => {
      try {
        const history = await listChatMessages(accessToken, workspaceId, { limit: 80 });
        if (!cancelled) {
          ingest(history);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Unable to load chat history.");
        }
      }
      if (!cancelled) {
        connect();
      }
    };

    void bootstrap();

    const handleOnline = () => {
      backoffRef.current = 1000;
      connect();
    };
    window.addEventListener("online", handleOnline);
    window.addEventListener("focus", handleOnline);

    return () => {
      cancelled = true;
      stoppedRef.current = true;
      generationRef.current += 1;
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("focus", handleOnline);
      clearTimers();
      socketRef.current?.close();
      socketRef.current = null;
    };
  }, [accessToken, clearTimers, connect, ingest, workspaceId]);

  const send = useCallback(
    async (raw: string) => {
      const content = raw.trim();
      if (!content || !workspaceId || !accessToken) return;
      setSending(true);
      setError(null);
      const clientMessageId = crypto.randomUUID();
      pendingRef.current.set(clientMessageId, content);
      ingest([
        {
          id: `pending:${clientMessageId}`,
          workspace_id: workspaceId,
          sender_id: "pending",
          sender_name: "You",
          client_message_id: clientMessageId,
          content,
          created_at: new Date().toISOString(),
        },
      ]);

      const frame = JSON.stringify({
        type: "chat.send",
        content,
        client_message_id: clientMessageId,
      });

      try {
        const socket = socketRef.current;
        if (socket && socket.readyState === 1) {
          socket.send(frame);
        } else {
          const saved = await sendChatMessage(
            accessToken,
            workspaceId,
            content,
            clientMessageId
          );
          ingest([saved]);
          pendingRef.current.delete(clientMessageId);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to send message.");
      } finally {
        setSending(false);
      }
    },
    [accessToken, ingest, workspaceId]
  );

  return { messages, status, error, sending, send };
}
