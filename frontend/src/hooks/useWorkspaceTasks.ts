import { useCallback, useEffect, useRef, useState } from "react";
import {
  createWorkspaceTask,
  deleteWorkspaceTask,
  listWorkspaceTasks,
  updateWorkspaceTask,
  workspaceTasksSocketUrl,
} from "../lib/api";
import type { TaskPriority, TaskStatus, WorkspaceTask } from "../types";

type InboundTaskEvent =
  | { type: "tasks.ready" }
  | { type: "task.created"; task: WorkspaceTask }
  | { type: "task.updated"; task: WorkspaceTask }
  | { type: "task.deleted"; task_id: string }
  | { type: "pong" };

export function useWorkspaceTasks(workspaceId: string, accessToken: string) {
  const [tasks, setTasks] = useState<WorkspaceTask[]>([]);
  const [loading, setLoading] = useState(true);
  const [live, setLive] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const socketRef = useRef<WebSocket | null>(null);
  const stoppedRef = useRef(false);
  const reconnectRef = useRef<number | null>(null);

  const loadTasks = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await listWorkspaceTasks(accessToken, workspaceId);
      setTasks(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load tasks.");
    } finally {
      setLoading(false);
    }
  }, [accessToken, workspaceId]);

  useEffect(() => {
    stoppedRef.current = false;
    void loadTasks();

    const connect = () => {
      if (stoppedRef.current) return;
      const socket = new WebSocket(workspaceTasksSocketUrl(workspaceId, accessToken));
      socketRef.current = socket;

      socket.onopen = () => setLive(true);

      socket.onmessage = (event) => {
        let frame: InboundTaskEvent;
        try {
          frame = JSON.parse(event.data) as InboundTaskEvent;
        } catch {
          return;
        }
        if (frame.type === "task.created" || frame.type === "task.updated") {
          setTasks((prev) => {
            const exists = prev.some((t) => t.id === frame.task.id);
            if (!exists) return [...prev, frame.task];
            return prev.map((t) => (t.id === frame.task.id ? frame.task : t));
          });
          return;
        }
        if (frame.type === "task.deleted") {
          setTasks((prev) => prev.filter((t) => t.id !== frame.task_id));
        }
      };

      socket.onclose = (event) => {
        setLive(false);
        if (
          stoppedRef.current ||
          event.code === 1008 ||
          event.code === 4001 ||
          event.code === 4003
        ) {
          return;
        }
        reconnectRef.current = window.setTimeout(connect, 2000);
      };
    };

    connect();

    return () => {
      stoppedRef.current = true;
      if (reconnectRef.current !== null) {
        window.clearTimeout(reconnectRef.current);
      }
      socketRef.current?.close();
      socketRef.current = null;
    };
  }, [accessToken, loadTasks, workspaceId]);

  const createTask = useCallback(
    async (payload: {
      title: string;
      description?: string;
      status?: TaskStatus;
      priority?: TaskPriority;
      due_date?: string | null;
      assignee_id?: string | null;
    }) => {
      setError(null);
      const created = await createWorkspaceTask(accessToken, workspaceId, payload);
      setTasks((prev) =>
        prev.some((t) => t.id === created.id) ? prev : [...prev, created]
      );
      return created;
    },
    [accessToken, workspaceId]
  );

  const updateTask = useCallback(
    async (
      taskId: string,
      payload: {
        title?: string;
        description?: string;
        status?: TaskStatus;
        priority?: TaskPriority;
        due_date?: string | null;
        assignee_id?: string | null;
      }
    ) => {
      setError(null);
      const previous = tasks;
      if (payload.status) {
        setTasks((prev) =>
          prev.map((t) => (t.id === taskId ? { ...t, ...payload } : t))
        );
      }
      try {
        const updated = await updateWorkspaceTask(
          accessToken,
          workspaceId,
          taskId,
          payload
        );
        setTasks((prev) => prev.map((t) => (t.id === taskId ? updated : t)));
        return updated;
      } catch (err) {
        setTasks(previous);
        const msg = err instanceof Error ? err.message : "Failed to update task.";
        setError(msg);
        throw err;
      }
    },
    [accessToken, tasks, workspaceId]
  );

  const deleteTask = useCallback(
    async (taskId: string) => {
      setError(null);
      await deleteWorkspaceTask(accessToken, workspaceId, taskId);
      setTasks((prev) => prev.filter((t) => t.id !== taskId));
    },
    [accessToken, workspaceId]
  );

  return { tasks, loading, live, error, createTask, updateTask, deleteTask };
}
