import net from "node:net";
import { Redis } from "@hocuspocus/extension-redis";
import type { Extension } from "@hocuspocus/server";
import { createFastApiAuthenticator } from "./auth.js";
import { getConfig } from "./config.js";
import { createCollaborationServer } from "./server.js";
import { SupabaseDocumentStore } from "./store.js";

async function isTcpReachable(host: string, port: number, timeoutMs = 800): Promise<boolean> {
  return new Promise((resolve) => {
    const socket = new net.Socket();
    const done = (ok: boolean) => {
      socket.destroy();
      resolve(ok);
    };
    socket.setTimeout(timeoutMs);
    socket.once("connect", () => done(true));
    socket.once("timeout", () => done(false));
    socket.once("error", () => done(false));
    socket.connect(port, host);
  });
}

function isSupabaseConfigured(url: string, key: string): boolean {
  return (
    Boolean(url) &&
    Boolean(key) &&
    !url.includes("your-project-ref") &&
    !key.includes("your-supabase-service-role-key")
  );
}

async function main() {
  const config = getConfig();
  const extraExtensions: Extension[] = [];

  if (config.redisEnabled === "true") {
    extraExtensions.push(
      new Redis({
        host: config.redisHost,
        port: config.redisPort,
        identifier: config.instanceId,
      })
    );
    console.log(
      `[${config.instanceId}] Redis coordination enabled (${config.redisHost}:${config.redisPort})`
    );
  } else if (config.redisEnabled === "auto") {
    const reachable = await isTcpReachable(config.redisHost, config.redisPort);
    if (reachable) {
      extraExtensions.push(
        new Redis({
          host: config.redisHost,
          port: config.redisPort,
          identifier: config.instanceId,
        })
      );
      console.log(
        `[${config.instanceId}] Redis coordination connected (${config.redisHost}:${config.redisPort})`
      );
    } else {
      console.warn(
        `[${config.instanceId}] Redis unreachable at ${config.redisHost}:${config.redisPort}; running single-instance mode.`
      );
    }
  }

  const documentStore = isSupabaseConfigured(
    config.supabaseUrl,
    config.supabaseServiceRoleKey
  )
    ? new SupabaseDocumentStore(config.supabaseUrl, config.supabaseServiceRoleKey)
    : undefined;

  if (!documentStore) {
    console.warn(
      "[syncspace-collaboration-server] Supabase service-role credentials not configured; Yjs state will remain in memory."
    );
  }

  const server = createCollaborationServer({
    host: config.host,
    port: config.port,
    name: config.instanceId,
    authenticate:
      config.authMode === "none"
        ? undefined
        : createFastApiAuthenticator(config.apiUrl),
    documentStore,
    extraExtensions,
  });

  await server.listen();
  console.log(
    `[syncspace-collaboration-server] Listening on ws://${config.host}:${config.port}`
  );
}

main().catch((error: unknown) => {
  console.error("[syncspace-collaboration-server] Failed to start:", error);
  process.exit(1);
});
