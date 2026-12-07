import { useState, type DragEvent, type FormEvent } from "react";
import { useWorkspaceTasks } from "../hooks/useWorkspaceTasks";
import { listTaskActivities } from "../lib/api";
import type {
  TaskActivity,
  TaskPriority,
  TaskStatus,
  WorkspaceMember,
  WorkspaceRole,
  WorkspaceTask,
} from "../types";

const COLUMNS: Array<{ id: TaskStatus; label: string }> = [
  { id: "todo", label: "To Do" },
  { id: "in_progress", label: "In Progress" },
  { id: "completed", label: "Completed" },
];

const PRIORITIES: TaskPriority[] = ["low", "medium", "high", "urgent"];

const PRIORITY_BADGE: Record<TaskPriority, string> = {
  low: "border-slate-700 bg-slate-800 text-slate-300",
  medium: "border-sky-500/30 bg-sky-500/10 text-sky-300",
  high: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  urgent: "border-rose-500/40 bg-rose-500/15 text-rose-300",
};

interface WorkspaceKanbanBoardProps {
  workspaceId: string;
  workspaceRole: WorkspaceRole;
  accessToken: string;
  currentUserId: string;
  members: WorkspaceMember[];
}

function formatActivityText(activity: TaskActivity): string {
  const actor = activity.actor_username ?? "A member";
  if (activity.action === "created") return `${actor} created this task`;
  if (activity.action === "moved") {
    return `${actor} moved from ${String(activity.details.from_status ?? "")} to ${String(
      activity.details.to_status ?? ""
    )}`;
  }
  if (activity.action === "assigned") {
    return `${actor} assigned to ${String(
      activity.details.assignee_username ?? "member"
    )}`;
  }
  if (activity.action === "unassigned") return `${actor} unassigned this task`;
  return `${actor} updated ${
    Array.isArray(activity.details.changed_fields)
      ? activity.details.changed_fields.join(", ")
      : "task details"
  }`;
}

export function WorkspaceKanbanBoard({
  workspaceId,
  workspaceRole,
  accessToken,
  currentUserId,
  members,
}: WorkspaceKanbanBoardProps) {
  const { tasks, loading, live, error, createTask, updateTask, deleteTask } =
    useWorkspaceTasks(workspaceId, accessToken);

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState<TaskPriority>("medium");
  const [dueDate, setDueDate] = useState("");
  const [assigneeId, setAssigneeId] = useState("");
  const [creating, setCreating] = useState(false);

  const [editingTask, setEditingTask] = useState<WorkspaceTask | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [editPriority, setEditPriority] = useState<TaskPriority>("medium");
  const [editDueDate, setEditDueDate] = useState("");
  const [editAssigneeId, setEditAssigneeId] = useState("");

  const [draggingTaskId, setDraggingTaskId] = useState<string | null>(null);
  const [dragOverCol, setDragOverCol] = useState<TaskStatus | null>(null);

  const [activityTask, setActivityTask] = useState<WorkspaceTask | null>(null);
  const [activities, setActivities] = useState<TaskActivity[]>([]);
  const [loadingActivities, setLoadingActivities] = useState(false);

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    if (!title.trim()) return;
    setCreating(true);
    try {
      await createTask({
        title: title.trim(),
        description: description.trim(),
        priority,
        due_date: dueDate || null,
        assignee_id: assigneeId || null,
      });
      setTitle("");
      setDescription("");
      setPriority("medium");
      setDueDate("");
      setAssigneeId("");
    } finally {
      setCreating(false);
    }
  };

  const openEdit = (task: WorkspaceTask) => {
    setEditingTask(task);
    setEditTitle(task.title);
    setEditDescription(task.description);
    setEditPriority(task.priority);
    setEditDueDate(task.due_date ?? "");
    setEditAssigneeId(task.assignee_id ?? "");
  };

  const handleEditSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!editingTask || !editTitle.trim()) return;
    await updateTask(editingTask.id, {
      title: editTitle.trim(),
      description: editDescription.trim(),
      priority: editPriority,
      due_date: editDueDate || null,
      assignee_id: editAssigneeId || null,
    });
    setEditingTask(null);
  };

  const openActivity = async (task: WorkspaceTask) => {
    setActivityTask(task);
    setLoadingActivities(true);
    try {
      const list = await listTaskActivities(accessToken, workspaceId, task.id);
      setActivities(list);
    } finally {
      setLoadingActivities(false);
    }
  };

  const handleDrop = async (event: DragEvent<HTMLDivElement>, targetStatus: TaskStatus) => {
    event.preventDefault();
    const taskId = event.dataTransfer.getData("text/plain") || draggingTaskId;
    setDragOverCol(null);
    setDraggingTaskId(null);
    if (!taskId) return;
    const task = tasks.find((t) => t.id === taskId);
    if (!task || task.status === targetStatus) return;
    await updateTask(taskId, { status: targetStatus });
  };

  return (
    <section className="space-y-5 rounded-xl border border-slate-800 bg-slate-900 p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-white">Task Board</h2>
          <p className="text-xs text-slate-400">
            Organize, assign, and drag tasks across To Do, In Progress, and Completed.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs text-slate-300">
          <span
            className={`h-2 w-2 rounded-full ${
              live ? "bg-emerald-400" : "bg-amber-400"
            }`}
          />
          <span>{live ? "Live sync" : "Connecting"}</span>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300"
        >
          {error}
        </div>
      )}

      <form
        onSubmit={handleCreate}
        className="grid gap-3 rounded-lg border border-slate-800 bg-slate-950/60 p-4 sm:grid-cols-2 lg:grid-cols-6"
      >
        <input
          type="text"
          required
          maxLength={160}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Task title"
          aria-label="Task title"
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none lg:col-span-2"
        />
        <input
          type="text"
          maxLength={4000}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Description (optional)"
          aria-label="Task description"
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
        />
        <select
          aria-label="Task priority"
          value={priority}
          onChange={(e) => setPriority(e.target.value as TaskPriority)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        >
          {PRIORITIES.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
        <select
          aria-label="Task assignee"
          value={assigneeId}
          onChange={(e) => setAssigneeId(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        >
          <option value="">Unassigned</option>
          {members.map((m) => (
            <option key={m.user_id} value={m.user_id}>
              {m.username}
            </option>
          ))}
        </select>
        <div className="flex gap-2">
          <input
            type="date"
            aria-label="Task deadline"
            value={dueDate}
            onChange={(e) => setDueDate(e.target.value)}
            className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-2 py-2 text-xs text-white"
          />
          <button
            type="submit"
            disabled={creating || !title.trim()}
            className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
          >
            Add
          </button>
        </div>
      </form>

      {loading ? (
        <p className="text-xs text-slate-400">Loading tasks...</p>
      ) : (
        <div className="grid gap-4 md:grid-cols-3">
          {COLUMNS.map((col) => {
            const colTasks = tasks.filter((t) => t.status === col.id);
            const isOver = dragOverCol === col.id;
            return (
              <div
                key={col.id}
                data-testid={`kanban-col-${col.id}`}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOverCol(col.id);
                }}
                onDragLeave={() => setDragOverCol(null)}
                onDrop={(e) => void handleDrop(e, col.id)}
                className={`flex min-h-[16rem] flex-col rounded-xl border p-3 transition ${
                  isOver
                    ? "border-emerald-500/60 bg-emerald-500/5"
                    : "border-slate-800 bg-slate-950/70"
                }`}
              >
                <div className="mb-3 flex items-center justify-between px-1">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                    {col.label}
                  </h3>
                  <span className="rounded-full bg-slate-800 px-2 py-0.5 text-[11px] text-slate-400">
                    {colTasks.length}
                  </span>
                </div>

                <div className="space-y-2.5">
                  {colTasks.map((task) => {
                    const canDelete =
                      task.created_by === currentUserId ||
                      workspaceRole === "owner" ||
                      workspaceRole === "admin";
                    return (
                      <article
                        key={task.id}
                        draggable
                        onDragStart={(e) => {
                          setDraggingTaskId(task.id);
                          e.dataTransfer.setData("text/plain", task.id);
                        }}
                        onDragEnd={() => {
                          setDraggingTaskId(null);
                          setDragOverCol(null);
                        }}
                        className="cursor-grab rounded-lg border border-slate-800 bg-slate-900 p-3 shadow-sm hover:border-slate-700"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <h4 className="text-sm font-medium text-white">
                            {task.title}
                          </h4>
                          <span
                            className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold capitalize ${PRIORITY_BADGE[task.priority]}`}
                          >
                            {task.priority}
                          </span>
                        </div>

                        {task.description && (
                          <p className="mt-1.5 text-xs text-slate-400">
                            {task.description}
                          </p>
                        )}

                        <div className="mt-2.5 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                          <span>
                            {task.assignee_username
                              ? `@${task.assignee_username}`
                              : "Unassigned"}
                          </span>
                          {task.due_date && (
                            <span className="rounded bg-slate-800 px-1.5 py-0.5 text-slate-300">
                              Due {task.due_date}
                            </span>
                          )}
                        </div>

                        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-2">
                          <select
                            aria-label={`Move ${task.title}`}
                            value={task.status}
                            onChange={(e) =>
                              void updateTask(task.id, {
                                status: e.target.value as TaskStatus,
                              })
                            }
                            className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-[11px] text-slate-200"
                          >
                            {COLUMNS.map((c) => (
                              <option key={c.id} value={c.id}>
                                {c.label}
                              </option>
                            ))}
                          </select>

                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => void openActivity(task)}
                              className="rounded border border-slate-700 px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
                            >
                              Activity
                            </button>
                            <button
                              type="button"
                              onClick={() => openEdit(task)}
                              className="rounded border border-slate-700 px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
                            >
                              Edit
                            </button>
                            {canDelete && (
                              <button
                                type="button"
                                onClick={() => void deleteTask(task.id)}
                                className="rounded border border-slate-700 px-2 py-1 text-[11px] text-rose-300 hover:bg-slate-800"
                              >
                                Delete
                              </button>
                            )}
                          </div>
                        </div>
                      </article>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {editingTask && (
        <form
          onSubmit={handleEditSubmit}
          aria-label="Edit task"
          className="space-y-3 rounded-xl border border-emerald-500/30 bg-slate-950 p-4"
        >
          <h3 className="text-sm font-semibold text-white">
            Edit task: {editingTask.title}
          </h3>
          <div className="grid gap-3 sm:grid-cols-2">
            <input
              type="text"
              required
              value={editTitle}
              onChange={(e) => setEditTitle(e.target.value)}
              aria-label="Edit title"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <input
              type="text"
              value={editDescription}
              onChange={(e) => setEditDescription(e.target.value)}
              aria-label="Edit description"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <select
              aria-label="Edit priority"
              value={editPriority}
              onChange={(e) => setEditPriority(e.target.value as TaskPriority)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            >
              {PRIORITIES.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
            <select
              aria-label="Edit assignee"
              value={editAssigneeId}
              onChange={(e) => setEditAssigneeId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            >
              <option value="">Unassigned</option>
              {members.map((m) => (
                <option key={m.user_id} value={m.user_id}>
                  {m.username}
                </option>
              ))}
            </select>
            <input
              type="date"
              aria-label="Edit deadline"
              value={editDueDate}
              onChange={(e) => setEditDueDate(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
          </div>
          <div className="flex gap-2">
            <button
              type="submit"
              className="rounded-lg bg-emerald-500 px-4 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
            >
              Save task
            </button>
            <button
              type="button"
              onClick={() => setEditingTask(null)}
              className="rounded-lg border border-slate-700 px-4 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {activityTask && (
        <div
          role="region"
          aria-label="Task activity history"
          className="space-y-3 rounded-xl border border-slate-800 bg-slate-950 p-4"
        >
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">
              Activity History · {activityTask.title}
            </h3>
            <button
              type="button"
              onClick={() => setActivityTask(null)}
              className="text-xs text-slate-400 hover:text-white"
            >
              Close
            </button>
          </div>
          {loadingActivities ? (
            <p className="text-xs text-slate-400">Loading activity...</p>
          ) : activities.length === 0 ? (
            <p className="text-xs text-slate-500">No activity recorded yet.</p>
          ) : (
            <ul className="space-y-1.5 text-xs text-slate-300">
              {activities.map((item) => (
                <li key={item.id} className="flex justify-between gap-2">
                  <span>{formatActivityText(item)}</span>
                  <time className="text-slate-500">
                    {new Date(item.created_at).toLocaleString()}
                  </time>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
