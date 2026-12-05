import "dotenv/config";

export interface CollabConfig {
  host: string;
  port: number;
  redisHost: string;
  redisPort: number;
}

export function getConfig(): CollabConfig {
  return {
    host: process.env.HOST ?? "0.0.0.0",
    port: Number(process.env.PORT ?? 1234),
    redisHost: process.env.REDIS_HOST ?? "localhost",
    redisPort: Number(process.env.REDIS_PORT ?? 6379),
  };
}
