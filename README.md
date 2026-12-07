# SyncSpace

SyncSpace is a distributed, real-time collaborative development platform.

> **Current status:** Phase 10 — Containerisation, CI/CD & Deployment (Dockerfiles for all services, Docker Compose networking, `.gitlab-ci.yml`, structured JSON logging, and [Deployment Guide](docs/DEPLOYMENT.md)).

## Architecture Overview

```
┌───────────────────────────────┐
│   Frontend (Vite + React)     │
│   TypeScript + Tailwind CSS   │
│   http://localhost:5173       │
└───────┬───────────────┬───────┘
        │ REST + Chat WS│ WebSocket (Yjs, later)
        ▼               ▼
┌──────────────┐ ┌──────────────────────────┐
│ Main Backend │ │ Collaboration Server     │
│ FastAPI      │ │ Node.js + TS + Hocuspocus│
│ :8000        │ │ :1234                    │
└──────┬───────┘ └────────────┬─────────────┘
       │                      │
       └──────────┬───────────┘
                  ▼
      ┌───────────────────────┐      ┌──────────────────────┐
      │ Redis (Docker)        │      │ Supabase             │
      │ Cache & Pub/Sub :6379 │      │ Auth & PostgreSQL    │
      └───────────────────────┘      └──────────────────────┘
```

### Workspace Chat: WebSocket lifecycle and Redis Pub/Sub

Each workspace is its own chat room. A client opens `ws://localhost:8000/ws/workspaces/{id}/chat?token=<jwt>&after_id=<optional>`.

1. **Connect.** FastAPI accepts the socket, verifies the Supabase JWT, then checks `workspace_members`. Non-members are closed with a policy-violation code.
2. **Catch-up.** The server loads recent (or missed) PostgreSQL rows and sends `chat.ready`. The UI also fetches history over REST when the workspace page opens.
3. **Live send.** A `chat.send` frame is validated, persisted to `chat_messages` (idempotent on `client_message_id`), then published to Redis channel `syncspace:chat:{workspace_id}`.
4. **Fan-out.** Every FastAPI process runs a Redis subscriber. The originating instance does not special-case local sockets: Redis delivers the event to *all* subscribers, including itself. Each process then writes `chat.message` to the WebSockets it owns for that workspace. Users connected to different backend instances therefore see the same messages.
5. **Disconnect / reconnect.** Closing unregisters the socket on that process only. The client retries with exponential backoff, heartbeats (`ping`/`pong`), and `after_id` so missed rows are replayed. If the socket is down, send falls back to `POST /api/workspaces/{id}/messages`, which still publishes through Redis.
6. **Duplicates.** Retried sends reuse `client_message_id`. PostgreSQL has a unique index on `(workspace_id, sender_id, client_message_id)`; the API returns the original row, and the UI merges by server id.

If Redis is down, the backend falls back to an in-process bus so a single instance still works.

### Services & Responsibilities

| Directory | Stack | Responsibility |
| --- | --- | --- |
| `frontend/` | React, TypeScript, Vite, Tailwind CSS | Client UI and local editor experience |
| `backend/` | Python, FastAPI, Pydantic Settings | REST API, business logic, and service orchestration |
| `collaboration-server/` | Node.js, TypeScript, Hocuspocus, Yjs | Real-time CRDT document synchronization over WebSockets |
| `docker-compose.yml` | Docker, Redis 7 | Local infrastructure (Redis cache & distributed pub/sub) |
| *(External)* | Supabase | Authentication and persistent PostgreSQL storage |

### Database Migration (Supabase)

Apply these in order in your Supabase SQL Editor (or via `supabase db push`):

1. [001_phase2_auth_and_workspaces.sql](supabase/migrations/001_phase2_auth_and_workspaces.sql) — profiles, workspaces, members, invitations, RLS.
2. [002_phase3_workspace_chat.sql](supabase/migrations/002_phase3_workspace_chat.sql) — `chat_messages`, history indexes, duplicate-message unique index, RLS.
3. [003_phase5_collaborative_documents.sql](supabase/migrations/003_phase5_collaborative_documents.sql) — `documents` table (`yjs_state bytea`), language constraints, RLS.
4. [004_phase6_collaborative_notes.sql](supabase/migrations/004_phase6_collaborative_notes.sql) — `doc_type` (`code`/`note`) and `last_edited_by` on `documents`.
5. [005_phase7_workspace_tasks.sql](supabase/migrations/005_phase7_workspace_tasks.sql) — `tasks` and `task_activities` tables with RLS.
6. [006_phase8_notifications.sql](supabase/migrations/006_phase8_notifications.sql) — `notifications` table, unread index, email lookup RPC, and RLS.

### Running Tests

```bash
# Backend unit & API permission tests
cd backend && ./venv/bin/pytest -v

# Collaboration server sync, auth & persistence tests
cd collaboration-server && npm test

# Frontend route & component tests
cd frontend && npm test
```

## Repository Structure

```text
syncspace/
├── .env.example
├── .gitignore
├── docker-compose.yml
├── README.md
├── frontend/
│   ├── .env.example
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   ├── tsconfig.app.json
│   ├── tsconfig.node.json
│   ├── vite.config.ts
│   └── src/
│       ├── App.tsx
│       ├── index.css
│       ├── main.tsx
│       └── vite-env.d.ts
├── backend/
│   ├── .env.example
│   ├── requirements.txt
│   └── app/
│       ├── __init__.py
│       ├── main.py
│       ├── api/
│       │   ├── __init__.py
│       │   └── health.py
│       └── core/
│           ├── __init__.py
│           └── config.py
└── collaboration-server/
    ├── .env.example
    ├── package.json
    ├── tsconfig.json
    └── src/
        ├── config.ts
        └── index.ts
```

## Prerequisites

- **Docker & Docker Compose** (for Redis)
- **Python 3.11+** (for `backend/`)
- **Node.js 20.19+** (for `frontend/` and `collaboration-server/`, Node 22+ recommended for Hocuspocus v4)

## Environment Setup

Copy the environment templates before running services locally (never commit `.env` files):

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env
cp backend/.env.example backend/.env
cp collaboration-server/.env.example collaboration-server/.env
```

Fill in your Supabase project URL and keys in the `.env` files when ready to integrate authentication and persistence.

## Running Each Service

Run each service in a separate terminal from the project root (`syncspace/`).

### 1. Redis (Docker Compose)

```bash
docker compose up -d
```

Verify Redis is running and healthy:

```bash
docker compose ps
docker exec syncspace-redis redis-cli ping
# Expected output: PONG
```

### 2. Main Backend (FastAPI)

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Verify the health-check endpoint:

```bash
curl http://localhost:8000/health
# Expected output: {"status":"ok","service":"syncspace-backend","environment":"development"}
```

### 3. Collaboration Server (Hocuspocus)

```bash
cd collaboration-server
npm install
npm run dev
```

Verify the server is listening:

```bash
curl http://localhost:1234
# Expected output: Welcome to Hocuspocus!
```

### 4. Frontend (React + Vite + Tailwind CSS)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.
