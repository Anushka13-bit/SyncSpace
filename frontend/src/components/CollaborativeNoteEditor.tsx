import { useEffect, useMemo, useState } from "react";
import { HocuspocusProvider } from "@hocuspocus/provider";
import Collaboration from "@tiptap/extension-collaboration";
import CollaborationCaret from "@tiptap/extension-collaboration-caret";
import { EditorContent, useEditor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import { IndexeddbPersistence } from "y-indexeddb";
import * as Y from "yjs";
import {
  COLLAB_WS_URL,
  colorForUser,
  statusBadgeMeta,
  type CollabConnectionStatus,
  type CollaboratorPresence,
} from "../lib/collabColors";

interface CollabNoteSession {
  ydoc: Y.Doc;
  provider: HocuspocusProvider;
  userColor: string;
}

interface CollaborativeNoteEditorProps {
  workspaceId: string;
  noteId: string;
  accessToken: string;
  currentUserId: string;
  currentUsername: string;
  collabUrl?: string;
}

interface TiptapSurfaceProps {
  session: CollabNoteSession;
  currentUsername: string;
  status: CollabConnectionStatus;
  synced: boolean;
  offlineReady: boolean;
  authError: string | null;
  collaborators: CollaboratorPresence[];
  lastActivityLabel: string;
}

function TiptapSurface({
  session,
  currentUsername,
  status,
  synced,
  offlineReady,
  authError,
  collaborators,
  lastActivityLabel,
}: TiptapSurfaceProps) {
  const [linkInputOpen, setLinkInputOpen] = useState(false);
  const [linkUrl, setLinkUrl] = useState("https://");

  const editor = useEditor(
    {
      extensions: [
        StarterKit.configure({
          undoRedo: false,
          link: {
            openOnClick: false,
            autolink: true,
            defaultProtocol: "https",
          },
        }),
        Collaboration.configure({
          document: session.ydoc,
          field: "default",
        }),
        CollaborationCaret.configure({
          provider: session.provider,
          user: {
            name: currentUsername,
            color: session.userColor,
          },
        }),
      ],
    },
    [session]
  );

  const statusMeta = useMemo(
    () => statusBadgeMeta(status, synced, offlineReady),
    [offlineReady, status, synced]
  );

  const applyLink = () => {
    if (!editor) return;
    const trimmed = linkUrl.trim();
    if (!trimmed) {
      editor.chain().focus().extendMarkRange("link").unsetLink().run();
      setLinkInputOpen(false);
      return;
    }
    const safeUrl =
      trimmed.startsWith("https://") || trimmed.startsWith("http://")
        ? trimmed
        : `https://${trimmed}`;
    editor
      .chain()
      .focus()
      .extendMarkRange("link")
      .setLink({ href: safeUrl })
      .run();
    setLinkInputOpen(false);
  };

  const toolbarBtnClass = (active: boolean) =>
    `rounded-md border px-2.5 py-1 text-xs font-medium transition ${
      active
        ? "border-emerald-500/60 bg-emerald-500/20 text-emerald-300"
        : "border-slate-700 bg-slate-950 text-slate-300 hover:border-slate-500 hover:text-white"
    }`;

  return (
    <div className="flex flex-col overflow-hidden rounded-xl border border-slate-800 bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-4 py-3">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 text-xs text-slate-200">
            <span
              className={`h-2.5 w-2.5 rounded-full ${statusMeta.dot}`}
              aria-hidden="true"
            />
            <span data-testid="note-collab-status">{statusMeta.label}</span>
          </div>
          <span className="text-xs text-slate-400" data-testid="note-autosave">
            {lastActivityLabel}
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

      <div
        role="toolbar"
        aria-label="Note formatting"
        className="flex flex-wrap items-center gap-1.5 border-b border-slate-800 bg-slate-950/60 px-4 py-2"
      >
        <button
          type="button"
          onClick={() => editor?.chain().focus().toggleHeading({ level: 1 }).run()}
          className={toolbarBtnClass(Boolean(editor?.isActive("heading", { level: 1 })))}
        >
          H1
        </button>
        <button
          type="button"
          onClick={() => editor?.chain().focus().toggleHeading({ level: 2 }).run()}
          className={toolbarBtnClass(Boolean(editor?.isActive("heading", { level: 2 })))}
        >
          H2
        </button>
        <button
          type="button"
          onClick={() => editor?.chain().focus().toggleHeading({ level: 3 }).run()}
          className={toolbarBtnClass(Boolean(editor?.isActive("heading", { level: 3 })))}
        >
          H3
        </button>
        <span className="mx-1 h-4 w-px bg-slate-800" aria-hidden="true" />
        <button
          type="button"
          onClick={() => editor?.chain().focus().toggleBold().run()}
          className={toolbarBtnClass(Boolean(editor?.isActive("bold")))}
        >
          Bold
        </button>
        <button
          type="button"
          onClick={() => editor?.chain().focus().toggleItalic().run()}
          className={toolbarBtnClass(Boolean(editor?.isActive("italic")))}
        >
          Italic
        </button>
        <span className="mx-1 h-4 w-px bg-slate-800" aria-hidden="true" />
        <button
          type="button"
          onClick={() => editor?.chain().focus().toggleBulletList().run()}
          className={toolbarBtnClass(Boolean(editor?.isActive("bulletList")))}
        >
          Bullet list
        </button>
        <button
          type="button"
          onClick={() => editor?.chain().focus().toggleOrderedList().run()}
          className={toolbarBtnClass(Boolean(editor?.isActive("orderedList")))}
        >
          Numbered list
        </button>
        <button
          type="button"
          onClick={() => {
            const currentHref = editor?.getAttributes("link").href as
              | string
              | undefined;
            setLinkUrl(currentHref ?? "https://");
            setLinkInputOpen((open) => !open);
          }}
          className={toolbarBtnClass(Boolean(editor?.isActive("link")))}
        >
          Link
        </button>
        {editor?.isActive("link") && (
          <button
            type="button"
            onClick={() => editor.chain().focus().unsetLink().run()}
            className="rounded-md border border-slate-700 px-2.5 py-1 text-xs text-rose-300 hover:bg-slate-800"
          >
            Unlink
          </button>
        )}
      </div>

      {linkInputOpen && (
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-800 bg-slate-950 px-4 py-2">
          <input
            type="url"
            value={linkUrl}
            onChange={(e) => setLinkUrl(e.target.value)}
            placeholder="https://example.com"
            aria-label="Link URL"
            className="flex-1 rounded-md border border-slate-700 bg-slate-900 px-3 py-1 text-xs text-white focus:border-emerald-500 focus:outline-none"
          />
          <button
            type="button"
            onClick={applyLink}
            className="rounded-md bg-emerald-500 px-3 py-1 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
          >
            Apply link
          </button>
          <button
            type="button"
            onClick={() => setLinkInputOpen(false)}
            className="rounded-md border border-slate-700 px-3 py-1 text-xs text-slate-300 hover:bg-slate-800"
          >
            Cancel
          </button>
        </div>
      )}

      {authError && (
        <div
          role="alert"
          className="border-b border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-300"
        >
          {authError}
        </div>
      )}

      <div className="min-h-[24rem] p-6">
        <EditorContent editor={editor} />
      </div>
    </div>
  );
}

export function CollaborativeNoteEditor({
  workspaceId,
  noteId,
  accessToken,
  currentUserId,
  currentUsername,
  collabUrl = COLLAB_WS_URL,
}: CollaborativeNoteEditorProps) {
  const [session, setSession] = useState<CollabNoteSession | null>(null);
  const [status, setStatus] = useState<CollabConnectionStatus>("connecting");
  const [synced, setSynced] = useState(false);
  const [offlineReady, setOfflineReady] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const [collaborators, setCollaborators] = useState<CollaboratorPresence[]>([]);
  const [lastSavedAt, setLastSavedAt] = useState<Date | null>(null);

  const userColor = useMemo(() => colorForUser(currentUserId), [currentUserId]);
  const documentName = `workspace:${workspaceId}:doc:${noteId}`;

  useEffect(() => {
    const ydoc = new Y.Doc();
    setSynced(false);
    setOfflineReady(false);
    setAuthError(null);
    setStatus("connecting");

    let indexeddb: IndexeddbPersistence | null = null;
    if (typeof indexedDB !== "undefined") {
      indexeddb = new IndexeddbPersistence(`syncspace-doc-${noteId}`, ydoc);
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
        if (state) {
          setLastSavedAt(new Date());
        }
      },
      onAuthenticationFailed: ({ reason }) => {
        setAuthError(reason || "Authentication failed for this note.");
        setStatus("auth_failed");
      },
    });

    provider.setAwarenessField("user", {
      userId: currentUserId,
      name: currentUsername,
      color: userColor,
    });

    const handleDocUpdate = () => {
      setLastSavedAt(new Date());
    };
    ydoc.on("update", handleDocUpdate);

    let disposed = false;

    const syncAwareness = () => {
      queueMicrotask(() => {
        if (disposed) return;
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
      });
    };

    syncAwareness();
    provider.awareness?.on("change", syncAwareness);
    setSession({ ydoc, provider, userColor });

    return () => {
      disposed = true;
      ydoc.off("update", handleDocUpdate);
      provider.awareness?.off("change", syncAwareness);
      provider.destroy();
      indexeddb?.destroy();
      ydoc.destroy();
      setSession(null);
    };
  }, [
    accessToken,
    collabUrl,
    currentUserId,
    currentUsername,
    documentName,
    noteId,
    userColor,
  ]);

  if (!session) {
    return <p className="text-sm text-slate-400">Initializing collaborative note...</p>;
  }

  const lastActivityLabel = lastSavedAt
    ? `Auto-saved at ${lastSavedAt.toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      })}`
    : "Auto-save ready";

  return (
    <TiptapSurface
      session={session}
      currentUsername={currentUsername}
      status={status}
      synced={synced}
      offlineReady={offlineReady}
      authError={authError}
      collaborators={collaborators}
      lastActivityLabel={lastActivityLabel}
    />
  );
}
