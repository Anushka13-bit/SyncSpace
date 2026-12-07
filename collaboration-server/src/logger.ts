export type LogLevel = "info" | "warn" | "error";

export function logJson(
  level: LogLevel,
  event: string,
  fields: Record<string, unknown> = {}
): void {
  const payload = {
    timestamp: new Date().toISOString(),
    level: level.toUpperCase(),
    service: "syncspace-collaboration-server",
    event,
    ...fields,
  };
  const line = JSON.stringify(payload);
  if (level === "error") {
    console.error(line);
  } else if (level === "warn") {
    console.warn(line);
  } else {
    console.log(line);
  }
}
