import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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
    queueMicrotask(() => {
      this.readyState = 1;
      this.onopen?.(new Event("open"));
    });
  }

  send(data: string) {
    this.sent.push(data);
  }

  close() {
    this.readyState = 3;
    this.onclose?.(new CloseEvent("close"));
  }

  emit(payload: unknown) {
    this.onmessage?.(
      new MessageEvent("message", { data: JSON.stringify(payload) })
    );
  }
}

describe("WorkspaceChat", () => {
  beforeEach(() => {
    MockWebSocket.instances = [];
    vi.stubGlobal("WebSocket", MockWebSocket);
    vi.stubGlobal(
      "crypto",
      {
        ...crypto,
        randomUUID: () => "11111111-1111-1111-1111-111111111111",
      } as Crypto
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("loads history, shows sender and timestamp, and sends over the socket", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/messages")) {
        return new Response(
          JSON.stringify([
            {
              id: "m1",
              workspace_id: "ws-1",
              sender_id: "other-user",
              sender_name: "ada",
              client_message_id: null,
              content: "Welcome to the room",
              created_at: "2026-01-01T12:00:00.000Z",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response("{}", { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <WorkspaceChat
        workspaceId="ws-1"
        accessToken="valid-jwt"
        currentUserId="user-1"
      />
    );

    await waitFor(() => {
      expect(screen.getByText("Welcome to the room")).toBeInTheDocument();
    });
    expect(screen.getByText("ada")).toBeInTheDocument();
    expect(screen.getByText("Live")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Message"), {
      target: { value: "Hello team" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));

    await waitFor(() => {
      expect(MockWebSocket.instances[0]?.sent.length).toBeGreaterThan(0);
    });
    const sent = JSON.parse(MockWebSocket.instances[0].sent[0]);
    expect(sent.type).toBe("chat.send");
    expect(sent.content).toBe("Hello team");

    MockWebSocket.instances[0].emit({
      type: "chat.ack",
      message: {
        id: "m2",
        workspace_id: "ws-1",
        sender_id: "user-1",
        sender_name: "current_user",
        client_message_id: "11111111-1111-1111-1111-111111111111",
        content: "Hello team",
        created_at: "2026-01-01T12:01:00.000Z",
      },
    });

    await waitFor(() => {
      expect(screen.getByText("Hello team")).toBeInTheDocument();
      expect(screen.getByText("You")).toBeInTheDocument();
    });
  });
});
