import "dotenv/config";

export interface CollabConfig {
  host: string;
  port: number;
  instanceId: string;
  authMode: "fastapi" | "none";
  apiUrl: string;
  redisHost: string;
  redisPort: number;
  redisEnabled: "auto" | "true" | "false";
  supabaseUrl: string;
  supabaseServiceRoleKey: string;
}

export function getConfig(): CollabConfig {
  const rawRedisMode = (process.env.REDIS_ENABLED ?? "auto").toLowerCase();
  const redisEnabled =
    rawRedisMode === "true" || rawRedisMode === "false" ? rawRedisMode : "auto";
  const authMode =
    (process.env.AUTH_MODE ?? "fastapi").toLowerCase() === "none"
      ? "none"
      : "fastapi";

  return {
    host: process.env.HOST ?? "0.0.0.0",
    port: Number(process.env.PORT ?? 1234),
    instanceId: process.env.INSTANCE_ID ?? `collab-${process.pid}`,
    authMode,
    apiUrl: (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, ""),
    redisHost: process.env.REDIS_HOST ?? "localhost",
    redisPort: Number(process.env.REDIS_PORT ?? 6379),
    redisEnabled,
    supabaseUrl: process.env.SUPABASE_URL ?? "",
    supabaseServiceRoleKey: process.env.SUPABASE_SERVICE_ROLE_KEY ?? "",
  };
}
