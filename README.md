# SyncSpace

SyncSpace is a distributed, real-time collaborative development platform.

> **Current status:** Phase 2 — Authentication, User Profiles, Workspaces, Roles, Invitations, and RLS Policies.

## Architecture Overview

```
┌───────────────────────────────┐
│   Frontend (Vite + React)     │
│   TypeScript + Tailwind CSS   │
│   http://localhost:5173       │
└───────┬───────────────┬───────┘
        │ REST          │ WebSocket (Yjs)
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

### Services & Responsibilities

| Directory | Stack | Responsibility |
| --- | --- | --- |
| `frontend/` | React, TypeScript, Vite, Tailwind CSS | Client UI and local editor experience |
| `backend/` | Python, FastAPI, Pydantic Settings | REST API, business logic, and service orchestration |
| `collaboration-server/` | Node.js, TypeScript, Hocuspocus, Yjs | Real-time CRDT document synchronization over WebSockets |
| `docker-compose.yml` | Docker, Redis 7 | Local infrastructure (Redis cache & distributed pub/sub) |
| *(External)* | Supabase | Authentication and persistent PostgreSQL storage |

### Database Migration (Supabase)

Apply [001_phase2_auth_and_workspaces.sql](supabase/migrations/001_phase2_auth_and_workspaces.sql) in your Supabase SQL Editor (or via `supabase db push`) to create `profiles`, `workspaces`, `workspace_members`, `workspace_invitations`, triggers, and Row Level Security policies.

### Running Tests

```bash
# Backend unit & API permission tests
cd backend && ./venv/bin/pytest -v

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
