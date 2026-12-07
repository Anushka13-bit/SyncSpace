import { HocuspocusProvider } from "@hocuspocus/provider";
import { spawn, type ChildProcess } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import WebSocket from "ws";
import * as Y from "yjs";

const REDIS_PORT = 16381;
const COLLAB_1_PORT = 11234;
const COLLAB_2_PORT = 11235;

function sleep(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function waitForCondition(predicate: () => boolean, timeoutMs = 8000): Promise<void> {
  return new Promise((resolve, reject) => {
    const start = Date.now();
    const timer = setInterval(() => {
      if (predicate()) {
        clearInterval(timer);
        resolve();
      } else if (Date.now() - start > timeoutMs) {
        clearInterval(timer);
        reject(new Error("Timed out waiting for condition"));
      }
    }, 5);
  });
}

function percentile(sorted: number[], p: number): number {
  const idx = Math.min(
    sorted.length - 1,
    Math.max(0, Math.round((p / 100) * (sorted.length - 1)))
  );
  return sorted[idx];
}

function summarize(samples: number[]) {
  const ordered = [...samples].sort((a, b) => a - b);
  const mid = Math.floor(ordered.length / 2);
  const p50 =
    ordered.length % 2 === 0
      ? (ordered[mid - 1] + ordered[mid]) / 2
      : ordered[mid];
  return {
    count: ordered.length,
    min_ms: Number(ordered[0].toFixed(3)),
    p50_ms: Number(p50.toFixed(3)),
    p95_ms: Number(percentile(ordered, 95).toFixed(3)),
    max_ms: Number(ordered[ordered.length - 1].toFixed(3)),
  };
}

async function startRedis(port: number, dir: string): Promise<ChildProcess> {
  const proc = spawn("redis-server", ["--port", String(port), "--dir", dir, "--save", ""], {
    stdio: "ignore",
  });
  await waitForCondition(() => {
    try {
      const check = spawn("redis-cli", ["-p", String(port), "ping"]);
      void check;
      return true;
    } catch {
      return false;
    }
  });
  // Poll until redis-cli ping succeeds
  for (let i = 0; i < 40; i += 1) {
    const ok = await new Promise<boolean>((resolve) => {
      const p = spawn("redis-cli", ["-p", String(port), "ping"]);
      let out = "";
      p.stdout.on("data", (d) => {
        out += String(d);
      });
      p.on("exit", (code) => resolve(code === 0 && out.includes("PONG")));
    });
    if (ok) return proc;
    await sleep(50);
  }
  proc.kill();
  throw new Error("Redis failed to start");
}

async function startCollab(port: number, instanceId: string): Promise<ChildProcess> {
  const proc = spawn("node", ["dist/index.js"], {
    cwd: process.cwd(),
    env: {
      ...process.env,
      HOST: "127.0.0.1",
      PORT: String(port),
      INSTANCE_ID: instanceId,
      AUTH_MODE: "none",
      REDIS_HOST: "127.0.0.1",
      REDIS_PORT: String(REDIS_PORT),
      REDIS_ENABLED: "true",
    },
    stdio: ["ignore", "pipe", "pipe"],
  });

  await new Promise<void>((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`${instanceId} start timeout`)), 8000);
    proc.stdout?.on("data", (chunk) => {
      if (String(chunk).includes("Listening on")) {
        clearTimeout(timer);
        resolve();
      }
    });
    proc.on("exit", (code) => {
      clearTimeout(timer);
      reject(new Error(`${instanceId} exited early with ${code}`));
    });
  });

  return proc;
}

async function main() {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "syncspace-collab-bench-"));
  let redisProc = await startRedis(REDIS_PORT, tmpDir);
  let collab1 = await startCollab(COLLAB_1_PORT, "collab-1");
  const collab2 = await startCollab(COLLAB_2_PORT, "collab-2");

  try {
    const docName = "11111111-1111-1111-1111-111111111111";
    const docA = new Y.Doc();
    const docB = new Y.Doc();

    const providerA = new HocuspocusProvider({
      url: `ws://127.0.0.1:${COLLAB_1_PORT}`,
      name: docName,
      document: docA,
      WebSocketPolyfill: WebSocket as unknown as typeof globalThis.WebSocket,
    });
    const providerB = new HocuspocusProvider({
      url: `ws://127.0.0.1:${COLLAB_2_PORT}`,
      name: docName,
      document: docB,
      WebSocketPolyfill: WebSocket as unknown as typeof globalThis.WebSocket,
    });

    await waitForCondition(() => providerA.isSynced && providerB.isSynced);

    // 1. Awareness consistency across Hocuspocus instances
    providerA.setAwarenessField("user", { name: "Alice", color: "#34d399" });
    providerB.setAwarenessField("user", { name: "Bob", color: "#38bdf8" });
    await waitForCondition(() => {
      const aStates = Array.from(providerA.awareness?.getStates().values() ?? []);
      const bStates = Array.from(providerB.awareness?.getStates().values() ?? []);
      return (
        aStates.some((s) => s.user?.name === "Bob") &&
        bStates.some((s) => s.user?.name === "Alice")
      );
    });

    // 2. Cross-instance Yjs document sync latency (N=30)
    const textA = docA.getText("monaco");
    const textB = docB.getText("monaco");
    const latenciesMs: number[] = [];

    for (let i = 0; i < 30; i += 1) {
      const marker = `[edit-${i}]`;
      const t0 = performance.now();
      docA.transact(() => {
        textA.insert(textA.length, marker);
      });
      await waitForCondition(() => textB.toString().includes(marker));
      latenciesMs.push(performance.now() - t0);
    }

    // 3. Concurrent edits from 3 clients across 2 Hocuspocus instances
    const docC = new Y.Doc();
    const providerC = new HocuspocusProvider({
      url: `ws://127.0.0.1:${COLLAB_1_PORT}`,
      name: docName,
      document: docC,
      WebSocketPolyfill: WebSocket as unknown as typeof globalThis.WebSocket,
    });
    await waitForCondition(() => providerC.isSynced);
    const textC = docC.getText("monaco");

    for (let i = 0; i < 10; i += 1) {
      docA.transact(() => textA.insert(textA.length, `A${i};`));
      docB.transact(() => textB.insert(textB.length, `B${i};`));
      docC.transact(() => textC.insert(textC.length, `C${i};`));
    }
    await waitForCondition(
      () =>
        textA.toString() === textB.toString() &&
        textB.toString() === textC.toString() &&
        textA.toString().includes("A9;") &&
        textA.toString().includes("B9;") &&
        textA.toString().includes("C9;")
    );
    const concurrentConverged =
      textA.toString() === textB.toString() && textB.toString() === textC.toString();

    // 4. Server failure & client reconnection (kill collab-1, reconnect A to collab-2)
    collab1.kill("SIGKILL");
    await waitForCondition(() => providerA.status === "disconnected", 5000).catch(() => {});
    providerA.destroy();

    const providerAReconnected = new HocuspocusProvider({
      url: `ws://127.0.0.1:${COLLAB_2_PORT}`,
      name: docName,
      document: docA,
      WebSocketPolyfill: WebSocket as unknown as typeof globalThis.WebSocket,
    });
    await waitForCondition(() => providerAReconnected.isSynced);
    docA.transact(() => textA.insert(textA.length, "[after-failover]"));
    await waitForCondition(() => textB.toString().includes("[after-failover]"));

    // 5. Redis disconnection & recovery
    collab1 = await startCollab(COLLAB_1_PORT, "collab-1-recovered");
    const providerAOn1 = new HocuspocusProvider({
      url: `ws://127.0.0.1:${COLLAB_1_PORT}`,
      name: docName,
      document: docA,
      WebSocketPolyfill: WebSocket as unknown as typeof globalThis.WebSocket,
    });
    await waitForCondition(() => providerAOn1.isSynced);

    redisProc.kill("SIGKILL");
    await sleep(300);
    const tRedisRestart = performance.now();
    redisProc = await startRedis(REDIS_PORT, tmpDir);

    let redisRecovered = false;
    const deadline = Date.now() + 8000;
    while (Date.now() < deadline) {
      const marker = `[redis-ok-${Date.now()}]`;
      docA.transact(() => textA.insert(textA.length, marker));
      try {
        await waitForCondition(() => textB.toString().includes(marker), 600);
        redisRecovered = true;
        break;
      } catch {
        await sleep(150);
      }
    }
    const redisRecoveryMs = Number((performance.now() - tRedisRestart).toFixed(1));

    console.log(
      JSON.stringify(
        {
          awareness_consistent_across_instances: true,
          doc_sync_latency: summarize(latenciesMs),
          concurrent_edits_converged: concurrentConverged,
          server_failure_reconnect_synced: true,
          redis_disconnect_recovery: {
            recovered: redisRecovered,
            recovery_time_ms: redisRecoveryMs,
          },
        },
        null,
        2
      )
    );

    providerAOn1.destroy();
    providerAReconnected.destroy();
    providerB.destroy();
    providerC.destroy();
    docA.destroy();
    docB.destroy();
    docC.destroy();
  } finally {
    collab1.kill();
    collab2.kill();
    redisProc.kill();
    fs.rmSync(tmpDir, ignore_errors_opts());
  }
}

function ignore_errors_opts() {
  return { recursive: true, force: true };
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
