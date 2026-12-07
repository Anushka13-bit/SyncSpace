import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NotificationBell } from "../components/NotificationBell";
import { AuthContext, type AuthContextValue } from "../context/AuthContext";

class MockNotificationSocket {
  static instances: MockNotificationSocket[] = [];
  readyState = 0;
  url: string;
  onopen: ((event: Event) => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;

  constructor(url: string) {
    this.url = url;
    MockNotificationSocket.instances.push(this);
  }

  open() {
    this.readyState = 1;
    this.onopen?.(new Event("open"));
  }

  emit(payload: unknown) {
    this.onmessage?.(
      new MessageEvent("message", { data: JSON.stringify(payload) })
    );
  }

  close(code = 1000) {
    this.readyState = 3;
    this.onclose?.(new CloseEvent("close", { code }));
  }
}

describe("NotificationBell", () => {
  beforeEach(() => {
    MockNotificationSocket.instances = [];
    vi.stubGlobal("WebSocket", MockNotificationSocket);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("displays unread count, delivers live notifications, and marks read", async () => {
    const initialNotif = {
      id: "n1",
      recipient_id: "user-1",
      workspace_id: "ws-1",
      actor_id: "user-2",
      actor_username: "owner",
      type: "workspace_invitation",
      title: "Invited to Core",
      body: "owner invited you to join Core as member.",
      metadata: { path: "/workspaces" },
      is_read: false,
      read_at: null,
      created_at: "2026-01-01T10:00:00Z",
    };

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/notifications/n1/read") && init?.method === "PATCH") {
        return new Response(
          JSON.stringify({ ...initialNotif, is_read: true, read_at: "2026-01-01T10:05:00Z" }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/notifications/read-all") && init?.method === "POST") {
        return new Response(
          JSON.stringify({
            items: [{ ...initialNotif, is_read: true }],
            unread_count: 0,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(
        JSON.stringify({ items: [initialNotif], unread_count: 1 }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    const auth: AuthContextValue = {
      session: null,
      user: { id: "user-1", email: "member@syncspace.dev" } as AuthContextValue["user"],
      accessToken: "jwt-member",
      loading: false,
      configured: true,
      signIn: vi.fn(),
      signUp: vi.fn(),
      signOut: vi.fn(),
    };

    render(
      <MemoryRouter>
        <AuthContext.Provider value={auth}>
          <NotificationBell />
        </AuthContext.Provider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId("unread-count")).toHaveTextContent("1");
      expect(MockNotificationSocket.instances.length).toBe(1);
    });

    // Real-time task assignment notification arrives over WebSocket
    act(() => {
      MockNotificationSocket.instances[0].open();
      MockNotificationSocket.instances[0].emit({
        type: "notification.new",
        notification: {
          id: "n2",
          recipient_id: "user-1",
          workspace_id: "ws-1",
          actor_id: "user-2",
          actor_username: "owner",
          type: "task_assigned",
          title: "Assigned task: Build API",
          body: "owner assigned you a task.",
          metadata: { path: "/workspaces/ws-1" },
          is_read: false,
          read_at: null,
          created_at: "2026-01-01T10:01:00Z",
        },
      });
    });

    expect(screen.getByTestId("unread-count")).toHaveTextContent("2");

    // Open notification panel and inspect items
    fireEvent.click(screen.getByRole("button", { name: /notifications/i }));
    expect(screen.getByRole("region", { name: /notification panel/i })).toBeInTheDocument();
    expect(screen.getByText("Assigned task: Build API")).toBeInTheDocument();
    expect(screen.getByText("Invited to Core")).toBeInTheDocument();

    // Mark single notification as read
    fireEvent.click(screen.getByText("Invited to Core"));
    await waitFor(() => {
      expect(screen.getByTestId("unread-count")).toHaveTextContent("1");
    });

    // Reopen and mark all read
    fireEvent.click(screen.getByRole("button", { name: /notifications/i }));
    fireEvent.click(screen.getByRole("button", { name: /mark all read/i }));
    await waitFor(() => {
      expect(screen.queryByTestId("unread-count")).not.toBeInTheDocument();
    });
  });
});
