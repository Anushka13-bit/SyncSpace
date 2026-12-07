# SyncSpace Deployment & Operations Guide

## 1. Container Architecture

| Service | Dockerfile | Port | Health Check |
| --- | --- | --- | --- |
| `redis` | `redis:7-alpine` | `6379` | `redis-cli ping` |
| `backend-1` / `backend-2` | [backend/Dockerfile](../backend/Dockerfile) | `8001`, `8002` -> `8000` | `GET /health` |
| `collab-1` / `collab-2` | [collaboration-server/Dockerfile](../collaboration-server/Dockerfile) | `1234`, `1235` -> `1234` | `GET /health` |
| `frontend` | [frontend/Dockerfile](../frontend/Dockerfile) | `5173` -> `80` | `GET /health` |

All services communicate over the isolated Docker bridge network `syncspace-net` defined in [docker-compose.yml](../docker-compose.yml) and [docker-compose.prod.yml](../docker-compose.prod.yml).

---

## 2. Secrets & Environment Variables

Never commit `.env` files or real credentials to Git.

### GitLab CI/CD Variables (Settings -> CI/CD -> Variables)

Configure the following as **Protected** and **Masked** variables in GitLab:

| Variable | Scope | Notes |
| --- | --- | --- |
| `SUPABASE_URL` | Backend, Collab, Frontend build | Project URL (`https://<ref>.supabase.co`) |
| `SUPABASE_ANON_KEY` | Backend, Frontend build | Public anon key (safe with RLS enabled) |
| `SUPABASE_SERVICE_ROLE_KEY` | Backend & Collab **only** | **Never** pass to `frontend` |
| `CORS_ORIGINS` | Backend | Comma-separated allowed frontend origins |
| `VITE_API_URL` | Frontend build arg | Public FastAPI URL |
| `VITE_COLLAB_URL` | Frontend build arg | Public Hocuspocus `wss://` URL |
| `VITE_SUPABASE_URL` | Frontend build arg | Same as `SUPABASE_URL` |
| `VITE_SUPABASE_ANON_KEY` | Frontend build arg | Same as `SUPABASE_ANON_KEY` |
| `DEPLOY_HOST` | Production deploy | Target server IP/hostname |
| `DEPLOY_USER` | Production deploy | SSH deploy user |
| `DEPLOY_SSH_KEY` | Production deploy (File/Masked) | Private SSH key for deployment host |

---

## 3. Running Locally with Docker Compose

1. Copy `.env.example` to `.env` and fill in your Supabase credentials.
2. Build and start all services:
   ```bash
   docker compose up -d --build
   ```
3. Check service health:
   ```bash
   docker compose ps
   curl http://localhost:8001/health
   curl http://localhost:8001/health/ready
   curl http://localhost:1234/health
   curl http://localhost:5173/health
   ```

---

## 4. Logging & Monitoring

- **FastAPI** emits single-line structured JSON logs (including `request_id`, `method`, `path`, `status_code`, `duration_ms`) and exposes:
  - `GET /health` — liveness
  - `GET /health/ready` — Redis Pub/Sub readiness
  - `GET /metrics` — uptime and active WebSocket room/user counts
- **Hocuspocus** emits structured JSON logs (`collab.connected`, `collab.disconnected`, `collab.auth_failed`) and exposes `GET /health`.
- View live container logs:
  ```bash
  docker compose logs -f backend-1 collab-1 redis
  ```

---

## 5. Production Deployment

1. Apply all SQL migrations in `supabase/migrations/` (`001` through `006`) in order.
2. Push to `main` to trigger `.gitlab-ci.yml`:
   - `test` -> runs Python (`pytest`), TypeScript, and Vitest checks.
   - `integration` -> runs API & collaboration integration tests against `redis:7-alpine`.
   - `build` -> builds and pushes tagged Docker images to `$CI_REGISTRY_IMAGE`.
   - `deploy` -> manual gate deploying [docker-compose.prod.yml](../docker-compose.prod.yml) on the target host.
