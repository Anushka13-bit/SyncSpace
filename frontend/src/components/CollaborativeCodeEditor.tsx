import { useEffect, useMemo, useRef, useState } from "react";
import Editor, { type OnMount } from "@monaco-editor/react";
import { HocuspocusProvider } from "@hocuspocus/provider";
import type * as monaco from "monaco-editor";
import { IndexeddbPersistence } from "y-indexeddb";
import { MonacoBinding } from "y-monaco";
import * as Y from "yjs";
import { ensureMonacoConfigured } from "../lib/monacoSetup";

ensureMonacoConfigured();

const COLLAB_WS_URL = (
  import.meta.env.VITE_COLLAB_URL ?? "ws://localhost:1234"
).replace(/\/$/, "");

const CURSOR_PALETTE = [
  "#34d399",
  "#38bdf8",
  "#f472b6",
  "#facc15",
  "#a78bfa",
  "#fb923c",
  "#2dd4bf",
  "#f87171",
];

function colorForUser(seed: string): string {
  let hash = 0;
  for (let i = 0; i < seed.length; i += 1) {
    hash = (hash * 31 + seed.charCodeAt(i)) >>> 0;
  }
  return CURSOR_PALETTE[hash % CURSOR_PALETTE.length];
}

export interface CollaboratorPresence {
  clientId: number;
  userId: string;
  name: string;
  color: string;
  isSelf: boolean;
}

export type CollabConnectionStatus =
  | "connecting"
  | "connected"
  | "disconnected"
  | "auth_failed";

interface CollaborativeCodeEditorProps {
  workspaceId: string;
  documentId: string;
  language: string;
  accessToken: string;
  currentUserId: string;
  currentUsername: string;
  collabUrl?: string;
}

function escapeCssContent(value: string): string {
  return value.replace(/\\/g, "\\\\").replace(/"/g, '\\"');
}

export function CollaborativeCodeEditor({
  workspaceId,
  documentId,
  language,
  accessToken,
  currentUserId,
  currentUsername,
  collabUrl = COLLAB_WS_URL,
}: CollaborativeCodeEditorProps) {
  const [status, setStatus] = useState<CollabConnectionStatus>("connecting");
  const [synced, setSynced] = useState(false);
  const [offlineReady, setOfflineReady] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const [collaborators, setCollaborators] = useState<CollaboratorPresence[]>([]);
  const [editorInstance, setEditorInstance] =
    useState<monaco.editor.IStandaloneCodeEditor | null>(null);

  const ydocRef = useRef<Y.Doc | null>(null);
  const providerRef = useRef<HocuspocusProvider | null>(null);
  const bindingRef = useRef<MonacoBinding | null>(null);

  const documentName = `workspace:${workspaceId}:doc:${documentId}`;
  const userColor = useMemo(() => colorForUser(currentUserId), [currentUserId]);

  useEffect(() => {
    const ydoc = new Y.Doc();
    ydocRef.current = ydoc;
    setSynced(false);
    setOfflineReady(false);
    setAuthError(null);
    setStatus("connecting");

    let indexeddb: IndexeddbPersistence | null = null;
    if (typeof indexedDB !== "undefined") {
      indexeddb = new IndexeddbPersistence(`syncspace-doc-${documentId}`, ydoc);
      indexeddb.on("synced", () => {
        setOfflineReady(true);
      });
    }

    const provider = new HocuspocusProvider({
      url: collabUrl,
      name: documentName,
      document: ydoc,
      token: accessToken,
      onStatus: ({ status: nextStatus }) => {
        setStatus((prev) =>
          prev === "auth_failed" ? "auth_failed" : (nextStatus as CollabConnectionStatus)
        );
      },
      onSynced: ({ state }) => {
        setSynced(state);
      },
      onAuthenticationFailed: ({ reason }) => {
        setAuthError(reason || "Authentication failed for this document.");
        setStatus("auth_failed");
      },
    });
    providerRef.current = provider;

    provider.setAwarenessField("user", {
      userId: currentUserId,
      name: currentUsername,
      color: userColor,
    });

    const syncAwareness = () => {
      const awareness = provider.awareness;
      if (!awareness) return;
      const list: CollaboratorPresence[] = [];
      awareness.getStates().forEach((state, clientId) => {
        const user = state.user as
          | { userId?: string; name?: string; color?: string }
          | undefined;
        if (!user?.name) return;
        list.push({
          clientId,
          userId: user.userId ?? String(clientId),
          name: user.name,
          color: user.color ?? "#34d399",
          isSelf: clientId === ydoc.clientID,
        });
      });
      list.sort((a, b) => Number(b.isSelf) - Number(a.isSelf));
      setCollaborators(list);
    };

    syncAwareness();
    provider.awareness?.on("change", syncAwareness);

    return () => {
      bindingRef.current?.destroy();
      bindingRef.current = null;
      provider.awareness?.off("change", syncAwareness);
      provider.destroy();
      providerRef.current = null;
      indexeddb?.destroy();
      ydoc.destroy();
      ydocRef.current = null;
    };
  }, [
    accessToken,
    collabUrl,
    currentUserId,
    currentUsername,
    documentId,
    documentName,
    userColor,
  ]);

  // Bind Monaco editor instance to the shared Y.Text and awareness
  useEffect(() => {
    const ydoc = ydocRef.current;
    const provider = providerRef.current;
    if (!editorInstance || !ydoc || !provider) return;

    const model = editorInstance.getModel();
    if (!model) return;

    bindingRef.current?.destroy();
    const ytext = ydoc.getText("monaco");
    const binding = new MonacoBinding(
      ytext,
      model,
      new Set([editorInstance]),
      provider.awareness
    );
    bindingRef.current = binding;

    return () => {
      binding.destroy();
      if (bindingRef.current === binding) {
        bindingRef.current = null;
      }
    };
  }, [editorInstance, documentName, accessToken]);

  const dynamicCursorCss = useMemo(() => {
    return collaborators
      .filter((c) => !c.isSelf)
      .map(
        (c) => `
          .yRemoteSelection-${c.clientId} {
            background-color: ${c.color};
          }
          .yRemoteSelectionHead-${c.clientId} {
            border-left-color: ${c.color};
          }
          .yRemoteSelectionHead-${c.clientId}::after {
            content: "${escapeCssContent(c.name)}";
            background-color: ${c.color};
          }
        `
      )
      .join("\n");
  }, [collaborators]);

  const handleMount: OnMount = (editor) => {
    setEditorInstance(editor);
  };

  const statusMeta = useMemo(() => {
    if (status === "auth_failed") {
      return { dot: "bg-rose-400", label: "Access denied" };
    }
    if (status === "connected" && synced) {
      return { dot: "bg-emerald-400", label: "Synced live" };
    }
    if (status === "connected") {
      return { dot: "bg-sky-400", label: "Syncing..." };
    }
    if (status === "connecting") {
      return { dot: "bg-amber-400", label: "Connecting..." };
    }
    return {
      dot: "bg-amber-400",
      label: offlineReady
        ? "Offline (edits saved locally)"
        : "Disconnected (reconnecting...)",
    };
  }, [offlineReady, status, synced]);

  return (
    <div className="flex flex-col overflow-hidden rounded-xl border border-slate-800 bg-slate-900">
      {dynamicCursorCss && <style>{dynamicCursorCss}</style>}

      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-4 py-3">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 text-xs text-slate-200">
            <span
              className={`h-2.5 w-2.5 rounded-full ${statusMeta.dot}`}
              aria-hidden="true"
            />
            <span data-testid="collab-status">{statusMeta.label}</span>
          </div>
          <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] font-mono text-slate-300">
            {language}
          </span>
        </div>

        <div
          className="flex flex-wrap items-center gap-2"
          aria-label="Connected collaborators"
        >
          {collaborators.map((person) => (
            <span
              key={person.clientId}
              className="inline-flex items-center gap-1.5 rounded-full border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-200"
            >
              <span
                className="h-2 w-2 rounded-full"
                style={{ backgroundColor: person.color }}
                aria-hidden="true"
              />
              <span>
                {person.name}
                {person.isSelf ? " (You)" : ""}
              </span>
            </span>
          ))}
        </div>
      </div>

      {authError && (
        <div
          role="alert"
          className="border-b border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-300"
        >
          {authError}
        </div>
      )}

      <div className="h-[34rem] w-full">
        <Editor
          height="100%"
          language={language}
          theme="vs-dark"
          onMount={handleMount}
          options={{
            minimap: { enabled: false },
            fontSize: 14,
            wordWrap: "on",
            automaticLayout: true,
            tabSize: 2,
          }}
        />
      </div>
    </div>
  );
}
