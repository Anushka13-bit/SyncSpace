import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as Y from "yjs";
import { CollaborativeCodeEditor } from "../components/CollaborativeCodeEditor";
import { WorkspaceDocuments } from "../components/WorkspaceDocuments";

const providerInstances: Array<{
  options: Record<string, unknown>;
  awareness: {
    states: Map<number, Record<string, unknown>>;
    listeners: Set<() => void>;
    getStates: () => Map<number, Record<string, unknown>>;
    setLocalStateField: (field: string, value: unknown) => void;
    on: (event: string, fn: () => void) => void;
    off: (event: string, fn: () => void) => void;
  };
  emitStatus: (status: string) => void;
  emitSynced: (state: boolean) => void;
  emitAuthFailed: (reason: string) => void;
  emitRemoteUser: (clientId: number, user: { name: string; color: string }) => void;
}> = [];

vi.mock("@hocuspocus/provider", () => {
  class MockHocuspocusProvider {
    options: Record<string, unknown>;
    awareness: (typeof providerInstances)[number]["awareness"];

    constructor(options: Record<string, unknown>) {
      this.options = options;
      const ydoc = options.document as Y.Doc;
      const states = new Map<number, Record<string, unknown>>();
      const listeners = new Set<() => void>();

      this.awareness = {
        states,
        listeners,
        getStates: () => states,
        setLocalStateField: (field: string, value: unknown) => {
          const prev = states.get(ydoc.clientID) ?? {};
          states.set(ydoc.clientID, { ...prev, [field]: value });
          listeners.forEach((fn) => fn());
        },
        on: (_event: string, fn: () => void) => {
          listeners.add(fn);
        },
        off: (_event: string, fn: () => void) => {
          listeners.delete(fn);
        },
      };

      providerInstances.push({
        options,
        awareness: this.awareness,
        emitStatus: (status: string) => {
          const cb = options.onStatus as ((args: { status: string }) => void) | undefined;
          cb?.({ status });
        },
        emitSynced: (state: boolean) => {
          const cb = options.onSynced as ((args: { state: boolean }) => void) | undefined;
          cb?.({ state });
        },
        emitAuthFailed: (reason: string) => {
          const cb = options.onAuthenticationFailed as
            | ((args: { reason: string }) => void)
            | undefined;
          cb?.({ reason });
        },
        emitRemoteUser: (clientId: number, user: { name: string; color: string }) => {
          states.set(clientId, { user });
          listeners.forEach((fn) => fn());
        },
      });
    }

    setAwarenessField(field: string, value: unknown) {
      this.awareness.setLocalStateField(field, value);
    }

    destroy() {}
  }

  return { HocuspocusProvider: MockHocuspocusProvider };
});

vi.mock("../lib/monacoSetup", () => ({
  ensureMonacoConfigured: vi.fn(),
}));

vi.mock("@monaco-editor/react", () => ({
  loader: { config: vi.fn() },
  default: () => <div data-testid="monaco-editor-mock" />,
}));

vi.mock("y-monaco", () => ({
  MonacoBinding: class {
    destroy() {}
  },
}));

describe("CollaborativeCodeEditor", () => {
  beforeEach(() => {
    providerInstances.length = 0;
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows live sync status, connected collaborators, and handles auth failure", () => {
    render(
      <CollaborativeCodeEditor
        workspaceId="ws-1"
        documentId="doc-1"
        language="typescript"
        accessToken="jwt-123"
        currentUserId="user-1"
        currentUsername="alice_dev"
      />
    );

    const provider = providerInstances[0];
    expect(provider.options.name).toBe("workspace:ws-1:doc:doc-1");
    expect(provider.options.token).toBe("jwt-123");
    expect(screen.getByText("alice_dev (You)")).toBeInTheDocument();
    expect(screen.getByTestId("collab-status")).toHaveTextContent("Connecting...");

    act(() => {
      provider.emitStatus("connected");
      provider.emitSynced(true);
      provider.emitRemoteUser(999, { name: "bob_dev", color: "#38bdf8" });
    });

    expect(screen.getByTestId("collab-status")).toHaveTextContent("Synced live");
    expect(screen.getByText("bob_dev")).toBeInTheDocument();

    act(() => {
      provider.emitAuthFailed("You are not a member of this workspace.");
    });

    expect(screen.getByTestId("collab-status")).toHaveTextContent("Access denied");
    expect(screen.getByRole("alert")).toHaveTextContent("not a member");
  });

  it("lists and creates workspace code documents", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input).endsWith("/documents") && init?.method === "POST") {
        return new Response(
          JSON.stringify({
            id: "doc-2",
            workspace_id: "ws-1",
            title: "app.py",
            language: "python",
            created_by: "user-1",
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
          }),
          { status: 201, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter>
        <WorkspaceDocuments
          workspaceId="ws-1"
          workspaceRole="member"
          accessToken="jwt-123"
          currentUserId="user-1"
        />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/no code documents yet/i)).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Document title"), {
      target: { value: "app.py" },
    });
    fireEvent.change(screen.getByLabelText("Document language"), {
      target: { value: "python" },
    });
    fireEvent.click(screen.getByRole("button", { name: /new document/i }));

    await waitFor(() => {
      expect(screen.getByText("app.py")).toBeInTheDocument();
    });
  });
});
