import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as Y from "yjs";
import { CollaborativeNoteEditor } from "../components/CollaborativeNoteEditor";
import { WorkspaceNotes } from "../components/WorkspaceNotes";
import { AuthContext, type AuthContextValue } from "../context/AuthContext";
import { NoteEditorPage } from "../pages/NoteEditorPage";

const providerInstances: Array<{
  options: Record<string, unknown>;
  awareness: {
    doc: Y.Doc;
    clientID: number;
    states: Map<number, Record<string, unknown>>;
    listeners: Set<(changed: unknown, origin: unknown) => void>;
    getStates: () => Map<number, Record<string, unknown>>;
    getLocalState: () => Record<string, unknown> | null;
    setLocalStateField: (field: string, value: unknown) => void;
    on: (event: string, fn: (changed: unknown, origin: unknown) => void) => void;
    off: (event: string, fn: (changed: unknown, origin: unknown) => void) => void;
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
      const listeners = new Set<(changed: unknown, origin: unknown) => void>();

      this.awareness = {
        doc: ydoc,
        clientID: ydoc.clientID,
        states,
        listeners,
        getStates: () => states,
        getLocalState: () => states.get(ydoc.clientID) ?? null,
        setLocalStateField: (field: string, value: unknown) => {
          const prev = states.get(ydoc.clientID) ?? {};
          states.set(ydoc.clientID, { ...prev, [field]: value });
          listeners.forEach((fn) => fn({ added: [], updated: [ydoc.clientID], removed: [] }, "local"));
        },
        on: (_event: string, fn: (changed: unknown, origin: unknown) => void) => {
          listeners.add(fn);
        },
        off: (_event: string, fn: (changed: unknown, origin: unknown) => void) => {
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
          listeners.forEach((fn) => fn({ added: [clientId], updated: [], removed: [] }, "remote"));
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

describe("CollaborativeNoteEditor & WorkspaceNotes", () => {
  beforeEach(() => {
    providerInstances.length = 0;
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders Tiptap toolbar, sync status, auto-save indicator, and connected users", async () => {
    render(
      <CollaborativeNoteEditor
        workspaceId="ws-1"
        noteId="note-1"
        accessToken="jwt-note"
        currentUserId="user-1"
        currentUsername="alice_dev"
      />
    );

    await waitFor(() => {
      expect(screen.getByRole("toolbar", { name: /note formatting/i })).toBeInTheDocument();
    });

    expect(screen.getByRole("button", { name: "H1" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Bold" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Italic" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Bullet list" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Numbered list" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Link" })).toBeInTheDocument();

    const provider = providerInstances[0];
    expect(provider.options.name).toBe("workspace:ws-1:doc:note-1");
    await waitFor(() => {
      expect(screen.getByText("alice_dev (You)")).toBeInTheDocument();
    });

    act(() => {
      provider.emitStatus("connected");
      provider.emitSynced(true);
      provider.emitRemoteUser(777, { name: "carol_dev", color: "#f472b6" });
    });

    expect(screen.getByTestId("note-collab-status")).toHaveTextContent("Synced live");
    expect(screen.getByTestId("note-autosave")).toHaveTextContent(/auto-saved at/i);
    await waitFor(() => {
      expect(screen.getByText("carol_dev")).toBeInTheDocument();
    });

    act(() => {
      provider.emitAuthFailed("You are not a member of this workspace.");
    });
    expect(screen.getByTestId("note-collab-status")).toHaveTextContent("Access denied");
    expect(screen.getByRole("alert")).toHaveTextContent("not a member");
  });

  it("creates, lists with last activity, and deletes notes inside a workspace", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/notes") && init?.method === "POST") {
        return new Response(
          JSON.stringify({
            id: "note-2",
            workspace_id: "ws-1",
            title: "Design Doc",
            doc_type: "note",
            language: "markdown",
            created_by: "user-1",
            created_by_username: "alice_dev",
            last_edited_by: "user-1",
            last_edited_by_username: "alice_dev",
            created_at: "2026-01-01T10:00:00Z",
            updated_at: "2026-01-01T10:05:00Z",
          }),
          { status: 201, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/notes/note-2") && init?.method === "DELETE") {
        return new Response(null, { status: 204 });
      }
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter>
        <WorkspaceNotes
          workspaceId="ws-1"
          workspaceRole="member"
          accessToken="jwt-123"
          currentUserId="user-1"
        />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/no collaborative notes yet/i)).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Note title"), {
      target: { value: "Design Doc" },
    });
    fireEvent.click(screen.getByRole("button", { name: /new note/i }));

    await waitFor(() => {
      expect(screen.getByText("Design Doc")).toBeInTheDocument();
      expect(screen.getByText(/last activity/i)).toHaveTextContent("alice_dev");
    });

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    await waitFor(() => {
      expect(screen.queryByText("Design Doc")).not.toBeInTheDocument();
    });
  });

  it("displays document information and last activity on NoteEditorPage", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/profiles/me")) {
        return new Response(
          JSON.stringify({
            id: "user-1",
            email: "alice@syncspace.dev",
            username: "alice_dev",
            avatar_url: null,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(
        JSON.stringify({
          id: "note-1",
          workspace_id: "ws-1",
          title: "Runbook",
          doc_type: "note",
          language: "markdown",
          created_by: "user-1",
          created_by_username: "alice_dev",
          last_edited_by: "user-2",
          last_edited_by_username: "bob_dev",
          created_at: "2026-01-01T09:00:00Z",
          updated_at: "2026-01-01T11:30:00Z",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    const auth: AuthContextValue = {
      session: null,
      user: { id: "user-1", email: "alice@syncspace.dev" } as AuthContextValue["user"],
      accessToken: "jwt-123",
      loading: false,
      configured: true,
      signIn: vi.fn(),
      signUp: vi.fn(),
      signOut: vi.fn(),
    };

    render(
      <MemoryRouter initialEntries={["/workspaces/ws-1/notes/note-1"]}>
        <AuthContext.Provider value={auth}>
          <Routes>
            <Route
              path="/workspaces/:workspaceId/notes/:noteId"
              element={<NoteEditorPage />}
            />
          </Routes>
        </AuthContext.Provider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByLabelText("Document information")).toBeInTheDocument();
    });

    const info = screen.getByLabelText("Document information");
    expect(info).toHaveTextContent(/created by:\s*alice_dev/i);
    expect(info).toHaveTextContent(/last activity:.*by bob_dev/i);
  });
});
