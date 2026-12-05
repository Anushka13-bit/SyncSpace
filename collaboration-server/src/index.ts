import { Server } from "@hocuspocus/server";
import { getConfig } from "./config.js";

const config = getConfig();

const server = new Server({
  name: "syncspace-collaboration-server",
  address: config.host,
  port: config.port,
  async onListen({ port }) {
    console.log(
      `[syncspace-collaboration-server] Listening on ws://${config.host}:${port}`
    );
  },
});

server.listen().catch((error: unknown) => {
  console.error("[syncspace-collaboration-server] Failed to start:", error);
  process.exit(1);
});
