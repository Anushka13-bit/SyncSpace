import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { WorkspaceChat } from "../components/WorkspaceChat";

class MockWebSocket {
  static instances: MockWebSocket[] = [];
  readyState = 0;
  url: string;
  onopen: ((event: Event) => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  sent: string[] = [];

  constructor(url: string) {
    this.url = url;
    MockWebSocket.instances.push(this);
  }

  open() {
    this.readyState = 1;
    this.onopen?.(new Event("open"));
  }

  send(data: string) {
    this.sent.push(data);
  }

  close(code = 1000) {
    this.readyState = 3;
    this.onclose?.(new CloseEvent("close", { code }));
  }

  emit(payload: unknown) {
    this.onmessage?.(
      new MessageEvent("message", { data: JSON.stringify(payload) })
    );
  }
}

function mockHistoryResponse(messages: unknown[] = []) {
  return vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.includes("/messages")) {
      return new Response(JSON.stringify(messages), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    return new Response("{}", { status: 404 });
  });
}

describe("WorkspaceChat", () => {
  beforeEach(() => {
    MockWebSocket.instances = [];
    vi.stubGlobal("WebSocket", MockWebSocket);
    vi.stubGlobal("crypto", {
      ...crypto,
      randomUUID: () => "11111111-1111-1111-1111-111111111111",
    } as Crypto);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("loads history, shows sender and timestamp, and deduplicates ack + broadcast", async () => {
    vi.stubGlobal(
      "fetch",
      mockHistoryResponse([
        {
          id: "m1",
          workspace_id: "ws-1",
          sender_id: "other-user",
          sender_name: "ada",
          client_message_id: null,
          content: "Welcome to the room",
          created_at: "2026-01-01T12:00:00.000Z",
        },
      ])
    );

    render(
      <WorkspaceChat
        workspaceId="ws-1"
        accessToken="valid-jwt"
        currentUserId="user-1"
      />
    );

    await waitFor(() => {
      expect(screen.getByText("Welcome to the room")).toBeInTheDocument();
      expect(MockWebSocket.instances.length).toBe(1);
    });
    expect(screen.getByText("ada")).toBeInTheDocument();

    act(() => {
      MockWebSocket.instances[0].open();
    });
    expect(screen.getByText("Live")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Message"), {
      target: { value: "Hello team" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));

    const sent = JSON.parse(MockWebSocket.instances[0].sent[0]);
    expect(sent.type).toBe("chat.send");
    expect(sent.content).toBe("Hello team");

    const confirmed = {
      id: "m2",
      workspace_id: "ws-1",
      sender_id: "user-1",
      sender_name: "current_user",
      client_message_id: "11111111-1111-1111-1111-111111111111",
      content: "Hello team",
      created_at: "2026-01-01T12:01:00.000Z",
    };

    // Receiving both chat.ack and chat.message for the same ID renders only one row
    act(() => {
      MockWebSocket.instances[0].emit({ type: "chat.ack", message: confirmed });
      MockWebSocket.instances[0].emit({ type: "chat.message", message: confirmed });
    });

    expect(screen.getAllByText("Hello team")).toHaveLength(1);
    expect(screen.getByText("You")).toBeInTheDocument();
  });

  it("reconnects with after_id after drop and stops on policy rejection", async () => {
    vi.stubGlobal(
      "fetch",
      mockHistoryResponse([
        {
          id: "m1",
          workspace_id: "ws-1",
          sender_id: "other-user",
          sender_name: "ada",
          client_message_id: null,
          content: "First message",
          created_at: "2026-01-01T12:00:00.000Z",
        },
      ])
    );

    render(
      <WorkspaceChat
        workspaceId="ws-1"
        accessToken="valid-jwt"
        currentUserId="user-1"
      />
    );

    await waitFor(() => {
      expect(MockWebSocket.instances.length).toBe(1);
    });

    act(() => {
      MockWebSocket.instances[0].open();
    });

    // Unexpected drop (1006) triggers reconnecting state and reconnects after backoff
    vi.useFakeTimers();
    act(() => {
      MockWebSocket.instances[0].close(1006);
    });
    expect(screen.getByText("Reconnecting")).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(MockWebSocket.instances.length).toBe(2);
    expect(MockWebSocket.instances[1].url).toContain("after_id=m1");

    act(() => {
      MockWebSocket.instances[1].open();
      MockWebSocket.instances[1].emit({
        type: "chat.ready",
        messages: [
          {
            id: "m2",
            workspace_id: "ws-1",
            sender_id: "other-user",
            sender_name: "ada",
            client_message_id: null,
            content: "Missed while offline",
            created_at: "2026-01-01T12:02:00.000Z",
          },
        ],
      });
    });
    expect(screen.getByText("Missed while offline")).toBeInTheDocument();

    // Policy close (1008) stops automatic reconnect attempts
    act(() => {
      MockWebSocket.instances[1].emit({
        type: "error",
        detail: "You are not a member of this workspace.",
      });
      MockWebSocket.instances[1].close(1008);
      vi.advanceTimersByTime(5000);
    });
    expect(MockWebSocket.instances.length).toBe(2);
    expect(screen.getByText("Offline")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("not a member");
  });
});
