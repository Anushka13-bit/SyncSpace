import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { WorkspaceKanbanBoard } from "../components/WorkspaceKanbanBoard";
import type { WorkspaceMember, WorkspaceTask } from "../types";

class MockTaskSocket {
  static instances: MockTaskSocket[] = [];
  readyState = 0;
  url: string;
  onopen: ((event: Event) => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;

  constructor(url: string) {
    this.url = url;
    MockTaskSocket.instances.push(this);
  }

  open() {
    this.readyState = 1;
    this.onopen?.(new Event("open"));
  }

  emit(payload: unknown) {
    this.onmessage?.(new MessageEvent("message", { data: JSON.stringify(payload) }));
  }

  close(code = 1000) {
    this.readyState = 3;
    this.onclose?.(new CloseEvent("close", { code }));
  }
}

const MEMBERS: WorkspaceMember[] = [
  {
    id: "m1",
    workspace_id: "ws-1",
    user_id: "user-1",
    role: "owner",
    joined_at: "2026-01-01T00:00:00Z",
    username: "alice_dev",
    avatar_url: null,
  },
  {
    id: "m2",
    workspace_id: "ws-1",
    user_id: "user-2",
    role: "member",
    joined_at: "2026-01-01T00:00:00Z",
    username: "bob_dev",
    avatar_url: null,
  },
];

describe("WorkspaceKanbanBoard", () => {
  beforeEach(() => {
    MockTaskSocket.instances = [];
    vi.stubGlobal("WebSocket", MockTaskSocket);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("creates, moves between columns, receives live WS updates, and shows activity", async () => {
    const baseTask: WorkspaceTask = {
      id: "t1",
      workspace_id: "ws-1",
      title: "Ship Kanban",
      description: "Build 3 columns",
      status: "todo",
      priority: "high",
      position: 0,
      due_date: "2026-12-25",
      assignee_id: "user-2",
      assignee_username: "bob_dev",
      created_by: "user-1",
      created_at: "2026-01-01T10:00:00Z",
      updated_at: "2026-01-01T10:00:00Z",
    };

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/tasks") && init?.method === "POST") {
        return new Response(JSON.stringify(baseTask), {
          status: 201,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.endsWith("/tasks/t1") && init?.method === "PATCH") {
        return new Response(
          JSON.stringify({ ...baseTask, status: "in_progress" }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/tasks/t1/activities")) {
        return new Response(
          JSON.stringify([
            {
              id: "a1",
              task_id: "t1",
              workspace_id: "ws-1",
              actor_id: "user-1",
              actor_username: "alice_dev",
              action: "moved",
              details: { from_status: "todo", to_status: "in_progress" },
              created_at: "2026-01-01T10:05:00Z",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <WorkspaceKanbanBoard
        workspaceId="ws-1"
        workspaceRole="owner"
        accessToken="jwt-123"
        currentUserId="user-1"
        members={MEMBERS}
      />
    );

    await waitFor(() => {
      expect(screen.getByTestId("kanban-col-todo")).toBeInTheDocument();
      expect(MockTaskSocket.instances.length).toBe(1);
    });

    act(() => {
      MockTaskSocket.instances[0].open();
    });
    expect(screen.getByText("Live sync")).toBeInTheDocument();

    // Create task
    fireEvent.change(screen.getByLabelText("Task title"), {
      target: { value: "Ship Kanban" },
    });
    fireEvent.change(screen.getByLabelText("Task description"), {
      target: { value: "Build 3 columns" },
    });
    fireEvent.change(screen.getByLabelText("Task priority"), {
      target: { value: "high" },
    });
    fireEvent.change(screen.getByLabelText("Task assignee"), {
      target: { value: "user-2" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    await waitFor(() => {
      expect(screen.getByText("Ship Kanban")).toBeInTheDocument();
    });
    expect(screen.getByText("@bob_dev")).toBeInTheDocument();

    // Move task to In Progress
    fireEvent.change(screen.getByLabelText("Move Ship Kanban"), {
      target: { value: "in_progress" },
    });
    await waitFor(() => {
      expect(screen.getByTestId("kanban-col-in_progress")).toHaveTextContent(
        "Ship Kanban"
      );
    });

    // Live WebSocket update moves it to Completed
    act(() => {
      MockTaskSocket.instances[0].emit({
        type: "task.updated",
        task: { ...baseTask, status: "completed" },
      });
    });
    expect(screen.getByTestId("kanban-col-completed")).toHaveTextContent(
      "Ship Kanban"
    );

    // Open Activity history
    fireEvent.click(screen.getByRole("button", { name: "Activity" }));
    await waitFor(() => {
      expect(screen.getByRole("region", { name: /task activity history/i })).toHaveTextContent(
        /alice_dev moved from todo to in_progress/i
      );
    });
  });
});
