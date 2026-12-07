# SyncSpace Phase 9: Distributed Systems & Horizontal Scaling Report

## 1. Multi-Instance Architecture

```mermaid
flowchart TB
    subgraph Clients["Browser / WebSocket Clients"]
        C1["Client A"]
        C2["Client B"]
        C3["Client C"]
    end

    subgraph FastAPI["FastAPI Cluster (Stateless REST + WS Hubs)"]
        B1["backend-1 (:8001)"]
        B2["backend-2 (:8002)"]
    end

    subgraph Collab["Hocuspocus Cluster (Yjs CRDT + Awareness)"]
        H1["collab-1 (:1234)"]
        H2["collab-2 (:1235)"]
    end

    R[("Redis (:6379)\nPub/Sub + Presence Hashes + Redlock")]
    PG[("Supabase PostgreSQL\nPersistent Data + Yjs Bytea")]

    C1 -->|REST / Chat / Presence / Notif WS| B1
    C2 -->|REST / Chat / Presence / Notif WS| B2
    C1 -->|Yjs Binary WS| H1
    C2 -->|Yjs Binary WS| H2
    C3 -->|Yjs Binary WS| H1

    H1 -.->|One-time onAuthenticate| B1
    H2 -.->|One-time onAuthenticate| B2

    B1 <-->|"syncspace:chat:*\nsyncspace:notifications:*\nsyncspace:presence:*"| R
    B2 <-->|"syncspace:chat:*\nsyncspace:notifications:*\nsyncspace:presence:*"| R

    H1 <-->|"@hocuspocus/extension-redis"| R
    H2 <-->|"@hocuspocus/extension-redis"| R

    B1 --> PG
    B2 --> PG
    H1 -->|"@hocuspocus/extension-database"| PG
    H2 -->|"@hocuspocus/extension-database"| PG
```

## 2. Distributed Systems Concepts Used

1. **Stateless Application Tier + Externalized State**:
   - FastAPI instances hold no authoritative workspace, notification, or presence state in process memory. Only active WebSocket socket handles live in each instance's local `ChatHub`, `NotificationHub`, and `PresenceHub`.
   - Shared state lives in **Supabase PostgreSQL** (durable source of truth) and **Redis** (ephemeral presence hashes `syncspace:presence:sessions:{workspace_id}` with TTL expiration).
2. **Publish/Subscribe (Pub/Sub) Fan-Out**:
   - When `backend-1` publishes a chat message, notification, or presence snapshot, it publishes to Redis (`syncspace:chat:{id}`, `syncspace:notifications:{user_id}`, `syncspace:presence:{id}`) instead of only broadcasting locally.
   - Every FastAPI instance subscribes via `psubscribe` and forwards received events to the WebSockets it owns.
3. **Conflict-Free Replicated Data Types (CRDTs via Yjs) + `@hocuspocus/extension-redis`**:
   - Yjs guarantees **Strong Eventual Consistency**: concurrent edits made by clients on `collab-1` and `collab-2` commute and merge deterministically without central locking on every keystroke.
   - `@hocuspocus/extension-redis` synchronizes Yjs updates, awareness/cursor states, and `SyncStep1`/`SyncStep2` initial state across Hocuspocus instances, using Redis distributed locks (`Redlock`) during debounced `onStoreDocument` writes so two instances do not overwrite PostgreSQL out of order.
4. **Resilience, Backoff & Catch-Up**:
   - FastAPI Pub/Sub listeners (`ChatHub`, `NotificationHub`, `PresenceHub`) reconnect with exponential backoff (`0.5s` to `10s`) if Redis restarts.
   - WebSocket clients reconnect with exponential backoff (`1s` to `15s`) and reconcile missed state (`after_id` for chat, `notifications.ready` for unread notifications, Yjs state vector sync + `y-indexeddb` for documents).

---

## 3. Test Plan & Measured Results

All measurements below were executed locally on macOS (loopback TCP `127.0.0.1`) against real multi-process instances and real `redis-server` processes using:
- `cd backend && PYTHONPATH=. ./venv/bin/python scripts/verify_scaling.py`
- `cd collaboration-server && npx tsx tests/scaling.bench.ts`

### A. FastAPI Multi-Instance & Redis Pub/Sub Results (`verify_scaling.py`)

| Test Case | Verification Method | Measured Result |
| --- | --- | --- |
| Two FastAPI instances | Spawn `uvicorn` on `:18001` & `:18002` with shared Redis `:16380` | Both healthy (`200 OK` on `/health`) |
| Server failure & failover | Terminate `backend-1` (`:18001`); probe `backend-2` (`:18002`) | `backend-2` remained healthy (`true`) |
| Cross-instance chat Pub/Sub latency | 30 sequential messages from `ChatHub` 1 -> Redis -> `ChatHub` 2 | `min = 0.121 ms`, `p50 = 0.161 ms`, `p95 = 0.187 ms`, `max = 0.301 ms` |
| Distributed presence consistency | User A joins on instance 1, User B joins on instance 2; then User A leaves | Both saw `2` online; after A left, instance 2 saw `1` online (`bob`) |
| Redis disconnection & recovery | Terminate `redis-server`, restart `redis-server`, wait for `ChatHub` fan-out to resume | Recovered (`true`) in `388.6 ms` |

### B. Hocuspocus Multi-Instance & Yjs Sync Results (`scaling.bench.ts`)

| Test Case | Verification Method | Measured Result |
| --- | --- | --- |
| Cross-instance awareness / cursors | Client A on `collab-1` (`:11234`), Client B on `collab-2` (`:11235`) | Both observed each other's awareness state (`true`) |
| Document synchronization latency | 30 sequential Yjs inserts from Client A (`collab-1`) -> Redis -> Client B (`collab-2`) | `min = 4.671 ms`, `p50 = 5.609 ms`, `p95 = 6.235 ms`, `max = 6.376 ms` |
| Concurrent multi-user edits | 3 clients (`A` & `C` on `collab-1`, `B` on `collab-2`) each perform 10 concurrent edits | All 3 converged to identical `Y.Text` state (`true`) |
| Hocuspocus failure & reconnect | `SIGKILL` `collab-1`; Client A reconnects to `collab-2` and edits | Synced with Client B (`true`) |
| Redis disconnection & recovery | `SIGKILL` Redis `:16381`, wait `300 ms`, restart Redis, probe cross-instance sync | Recovered (`true`) in `39 ms` |

---

## 4. Documented Bottlenecks & Scaling Limitations

1. **Single Redis Instance as a Bottleneck & SPOF**:
   - All FastAPI Pub/Sub channels (`syncspace:*`), presence hashes, and Hocuspocus Redis coordination flow through one Redis node. If Redis goes down, cross-instance fan-out pauses until Redis recovers.
   - *Mitigation*: Redis Sentinel / Redis Cluster (with hash-tag routing `{workspace_id}`), or dedicated Pub/Sub vs. persistence Redis clusters.
2. **Pub/Sub Broadcast Fan-Out (`O(instances * local_sockets)`)**:
   - Because `RedisBus` uses `psubscribe("syncspace:chat:*")`, every FastAPI instance receives every message for every workspace even if it has zero local sockets in that workspace.
   - *Mitigation*: Subscribe/unsubscribe dynamically per active workspace on each instance, or shard workspaces across sticky server pools.
3. **Full-Document `Y.Doc` Memory & Snapshot Persistence**:
   - Hocuspocus keeps active `Y.Doc`s in RAM and `@hocuspocus/extension-database` writes the full encoded `yjs_state` snapshot on debounced `onStoreDocument` under a Redis lock. Very large documents or high edit frequencies increase memory pressure and PostgreSQL `UPDATE` payload sizes.
   - *Mitigation*: Periodically compact/GC Yjs history, increase debounce windows, or store incremental Yjs update logs with periodic snapshotting.
4. **Thundering Herd on Server Restart / Reconnect**:
   - If a Hocuspocus or FastAPI node crashes with thousands of open WebSockets, all clients reconnecting simultaneously can spike `onAuthenticate` calls to FastAPI and `fetch` queries to PostgreSQL.
   - *Mitigation*: Client-side jittered exponential backoff and caching document permission checks briefly at the edge/gateway.
5. **PostgreSQL Connection Limits**:
   - Each FastAPI worker and Hocuspocus instance opens HTTP/DB connections to Supabase. Scaling to many containers requires connection pooling (e.g., Supavisor / PgBouncer in transaction mode).
