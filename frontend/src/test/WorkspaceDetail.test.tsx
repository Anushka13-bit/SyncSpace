import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthContext, type AuthContextValue } from "../context/AuthContext";
import { WorkspaceDetailPage } from "../pages/WorkspaceDetailPage";

function renderWorkspaceDetail(role: "owner" | "admin" | "member") {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith("/members")) {
      return new Response(
        JSON.stringify([
          {
            id: "m1",
            workspace_id: "ws-1",
            user_id: "user-1",
            role,
            joined_at: "2026-01-01T00:00:00Z",
            username: "current_user",
            avatar_url: null,
          },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    }
    if (
      url.includes("/messages") ||
      url.includes("/documents") ||
      url.endsWith("/notes") ||
      url.endsWith("/tasks")
    ) {
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    if (url.endsWith("/invitations")) {
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    return new Response(
      JSON.stringify({
        id: "ws-1",
        name: "SyncSpace Core",
        owner_id: "owner-1",
        role,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      }),
      { status: 200, headers: { "Content-Type": "application/json" } }
    );
  });

  vi.stubGlobal("fetch", fetchMock);

  const auth: AuthContextValue = {
    session: null,
    user: { id: "user-1", email: "dev@syncspace.dev" } as AuthContextValue["user"],
    accessToken: "valid-jwt",
    loading: false,
    configured: true,
    signIn: vi.fn(),
    signUp: vi.fn(),
    signOut: vi.fn(),
  };

  return render(
    <MemoryRouter initialEntries={["/workspaces/ws-1"]}>
      <AuthContext.Provider value={auth}>
        <Routes>
          <Route
            path="/workspaces/:workspaceId"
            element={<WorkspaceDetailPage />}
          />
        </Routes>
      </AuthContext.Provider>
    </MemoryRouter>
  );
}

class MockWebSocket {
  static instances: MockWebSocket[] = [];
  readyState = 1;
  url: string;
  onopen: ((event: Event) => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  sent: string[] = [];

  constructor(url: string) {
    this.url = url;
    MockWebSocket.instances.push(this);
    queueMicrotask(() => this.onopen?.(new Event("open")));
  }

  send(data: string) {
    this.sent.push(data);
  }

  close() {
    this.readyState = 3;
    this.onclose?.(new CloseEvent("close"));
  }
}

describe("WorkspaceDetailPage role controls", () => {
  beforeEach(() => {
    MockWebSocket.instances = [];
    vi.stubGlobal("WebSocket", MockWebSocket);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    MockWebSocket.instances = [];
  });

  it("shows delete, rename, and invite controls for owner", async () => {
    renderWorkspaceDetail("owner");
    await waitFor(() => {
      expect(screen.getByText("SyncSpace Core")).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /delete workspace/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /rename workspace/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /send invite/i })).toBeInTheDocument();
  });

  it("hides delete workspace button for admin while allowing rename and invite", async () => {
    renderWorkspaceDetail("admin");
    await waitFor(() => {
      expect(screen.getByText("SyncSpace Core")).toBeInTheDocument();
    });
    expect(screen.queryByRole("button", { name: /delete workspace/i })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /rename workspace/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /send invite/i })).toBeInTheDocument();
  });

  it("hides admin/owner settings and invite forms for regular members", async () => {
    renderWorkspaceDetail("member");
    await waitFor(() => {
      expect(screen.getByText("SyncSpace Core")).toBeInTheDocument();
    });
    expect(screen.queryByRole("button", { name: /delete workspace/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /rename workspace/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /send invite/i })).not.toBeInTheDocument();
  });
});
