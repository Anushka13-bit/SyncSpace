import { useCallback, useEffect, useRef, useState } from "react";
import {
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  notificationsSocketUrl,
} from "../lib/api";
import type { UserNotification } from "../types";

const MAX_BACKOFF_MS = 15000;

type InboundNotificationFrame =
  | { type: "notifications.ready"; unread_count: number; items: UserNotification[] }
  | { type: "notification.new"; notification: UserNotification }
  | { type: "pong" };

function mergeNotifications(
  current: UserNotification[],
  incoming: UserNotification[]
): UserNotification[] {
  const byId = new Map<string, UserNotification>();
  for (const item of current) {
    byId.set(item.id, item);
  }
  for (const item of incoming) {
    byId.set(item.id, item);
  }
  return [...byId.values()].sort((a, b) =>
    b.created_at.localeCompare(a.created_at)
  );
}

export function useNotifications(accessToken: string | null) {
  const [items, setItems] = useState<UserNotification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [connected, setConnected] = useState(false);

  const socketRef = useRef<WebSocket | null>(null);
  const backoffRef = useRef(1000);
  const reconnectTimerRef = useRef<number | null>(null);
  const stoppedRef = useRef(false);

  const refresh = useCallback(async () => {
    if (!accessToken) return;
    try {
      const data = await listNotifications(accessToken, { limit: 50 });
      setItems(data.items);
      setUnreadCount(data.unread_count);
    } catch {
      // Keep existing state if offline
    }
  }, [accessToken]);

  useEffect(() => {
    stoppedRef.current = false;
    if (!accessToken) {
      setItems([]);
      setUnreadCount(0);
      setConnected(false);
      return;
    }

    void refresh();

    const connect = () => {
      if (stoppedRef.current) return;
      const socket = new WebSocket(notificationsSocketUrl(accessToken));
      socketRef.current = socket;

      socket.onopen = () => {
        backoffRef.current = 1000;
        setConnected(true);
      };

      socket.onmessage = (event) => {
        let frame: InboundNotificationFrame;
        try {
          frame = JSON.parse(event.data) as InboundNotificationFrame;
        } catch {
          return;
        }
        if (frame.type === "notifications.ready") {
          setItems((prev) => mergeNotifications(prev, frame.items ?? []));
          setUnreadCount(frame.unread_count ?? 0);
          return;
        }
        if (frame.type === "notification.new" && frame.notification) {
          setItems((prev) => {
            const alreadyExisted = prev.some(
              (item) => item.id === frame.notification.id
            );
            const next = mergeNotifications(prev, [frame.notification]);
            if (!alreadyExisted && !frame.notification.is_read) {
              setUnreadCount((count) => count + 1);
            }
            return next;
          });
        }
      };

      socket.onclose = (event) => {
        setConnected(false);
        if (
          stoppedRef.current ||
          event.code === 1008 ||
          event.code === 4001 ||
          event.code === 4003
        ) {
          return;
        }
        const delay = backoffRef.current;
        backoffRef.current = Math.min(backoffRef.current * 2, MAX_BACKOFF_MS);
        reconnectTimerRef.current = window.setTimeout(connect, delay);
      };
    };

    connect();

    return () => {
      stoppedRef.current = true;
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current);
      }
      socketRef.current?.close();
      socketRef.current = null;
    };
  }, [accessToken, refresh]);

  const markRead = useCallback(
    async (notificationId: string) => {
      if (!accessToken) return;
      const updated = await markNotificationRead(accessToken, notificationId);
      setItems((prev) =>
        prev.map((item) => (item.id === notificationId ? updated : item))
      );
      setUnreadCount((count) => Math.max(0, count - 1));
    },
    [accessToken]
  );

  const markAllRead = useCallback(async () => {
    if (!accessToken) return;
    const data = await markAllNotificationsRead(accessToken);
    setItems(data.items);
    setUnreadCount(data.unread_count);
  }, [accessToken]);

  return { items, unreadCount, connected, markRead, markAllRead, refresh };
}
