import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { useNotifications } from "../hooks/useNotifications";
import type { UserNotification } from "../types";

function formatRelativeTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function NotificationBell() {
  const { accessToken } = useAuth();
  const navigate = useNavigate();
  const { items, unreadCount, connected, markRead, markAllRead } =
    useNotifications(accessToken);
  const [open, setOpen] = useState(false);

  const handleNotificationClick = async (item: UserNotification) => {
    if (!item.is_read) {
      await markRead(item.id);
    }
    setOpen(false);
    const targetPath = item.metadata?.path;
    if (typeof targetPath === "string" && targetPath.startsWith("/")) {
      navigate(targetPath);
    }
  };

  return (
    <div className="relative">
      <button
        type="button"
        aria-label="Notifications"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="relative flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-slate-500 hover:bg-slate-800"
      >
        <span>Alerts</span>
        {unreadCount > 0 && (
          <span
            data-testid="unread-count"
            className="inline-flex min-w-[1.25rem] items-center justify-center rounded-full bg-emerald-500 px-1.5 py-0.5 text-[10px] font-bold text-slate-950"
          >
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div
          role="region"
          aria-label="Notification panel"
          className="absolute right-0 z-50 mt-2 w-80 overflow-hidden rounded-xl border border-slate-800 bg-slate-900 shadow-2xl sm:w-96"
        >
          <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-semibold text-white">Notifications</h2>
              <span
                className={`h-2 w-2 rounded-full ${
                  connected ? "bg-emerald-400" : "bg-amber-400"
                }`}
                title={connected ? "Live" : "Reconnecting"}
              />
            </div>

            {unreadCount > 0 && (
              <button
                type="button"
                onClick={() => void markAllRead()}
                className="text-xs font-medium text-emerald-400 hover:underline"
              >
                Mark all read
              </button>
            )}
          </div>

          {items.length === 0 ? (
            <p className="px-4 py-8 text-center text-xs text-slate-500">
              You&apos;re all caught up.
            </p>
          ) : (
            <ul className="max-h-96 divide-y divide-slate-800 overflow-y-auto">
              {items.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => void handleNotificationClick(item)}
                    className={`w-full px-4 py-3 text-left transition hover:bg-slate-800/60 ${
                      item.is_read ? "opacity-70" : "bg-emerald-500/5"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-xs font-semibold text-white">
                        {!item.is_read && (
                          <span
                            className="mr-1.5 inline-block h-2 w-2 rounded-full bg-emerald-400"
                            aria-label="Unread"
                          />
                        )}
                        {item.title}
                      </p>
                      <time className="shrink-0 text-[10px] text-slate-500">
                        {formatRelativeTime(item.created_at)}
                      </time>
                    </div>
                    {item.body && (
                      <p className="mt-1 line-clamp-2 text-xs text-slate-400">
                        {item.body}
                      </p>
                    )}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
