"""Measure cross-instance FastAPI Chat/Presence latency and Redis recovery against real Redis."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import statistics
import subprocess
import tempfile
import time
import urllib.request
from typing import Any

from starlette.websockets import WebSocketState

from app.core.pubsub import RedisBus
from app.services.chat_hub import ChatHub
from app.services.presence_hub import PresenceHub
from app.services.presence_service import PresenceService, RedisPresenceStore

REDIS_PORT = 16380
REDIS_URL = f"redis://127.0.0.1:{REDIS_PORT}"


class LatencySocket:
    def __init__(self) -> None:
        self.events: list[tuple[float, dict[str, Any]]] = []
        self.client_state = WebSocketState.CONNECTED

    async def send_json(self, data: dict[str, Any]) -> None:
        self.events.append((time.perf_counter(), data))


def percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(round((p / 100.0) * (len(sorted_vals) - 1)))))
    return sorted_vals[idx]


def summarize(samples_ms: list[float]) -> dict[str, float]:
    ordered = sorted(samples_ms)
    return {
        "count": len(ordered),
        "min_ms": round(ordered[0], 3),
        "p50_ms": round(statistics.median(ordered), 3),
        "p95_ms": round(percentile(ordered, 95), 3),
        "max_ms": round(ordered[-1], 3),
    }


def start_redis(port: int, data_dir: str) -> subprocess.Popen[bytes]:
    proc = subprocess.Popen(
        ["redis-server", "--port", str(port), "--dir", data_dir, "--save", ""],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + 5.0
    while time.time() < deadline:
        res = subprocess.run(
            ["redis-cli", "-p", str(port), "ping"],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and "PONG" in res.stdout:
            return proc
        time.sleep(0.05)
    proc.terminate()
    raise RuntimeError("Failed to start isolated redis-server")


def wait_http_health(url: str, timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.1)
    raise RuntimeError(f"Timed out waiting for {url}")


async def run_benchmarks() -> dict[str, Any]:
    results: dict[str, Any] = {}
    tmp_dir = tempfile.mkdtemp(prefix="syncspace-redis-bench-")
    redis_proc = start_redis(REDIS_PORT, tmp_dir)

    backend_env = {**os.environ, "REDIS_URL": REDIS_URL, "APP_ENV": "benchmark"}
    backend_1 = subprocess.Popen(
        ["./venv/bin/uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "18001"],
        env=backend_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    backend_2 = subprocess.Popen(
        ["./venv/bin/uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "18002"],
        env=backend_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        wait_http_health("http://127.0.0.1:18001/health")
        wait_http_health("http://127.0.0.1:18002/health")
        results["two_fastapi_instances_healthy"] = True

        # Failover check: terminate backend-1, confirm backend-2 still serves /health
        backend_1.terminate()
        backend_1.wait(timeout=5)
        wait_http_health("http://127.0.0.1:18002/health")
        results["fastapi_failover_to_instance_2"] = True

        # Cross-instance Redis Pub/Sub chat latency benchmark (N=30)
        bus_1 = RedisBus(REDIS_URL)
        bus_2 = RedisBus(REDIS_URL)
        await bus_1.connect()
        await bus_2.connect()

        hub_1 = ChatHub(bus_1)
        hub_2 = ChatHub(bus_2)
        await hub_1.start()
        await hub_2.start()

        ws_id = "11111111-1111-1111-1111-111111111111"
        sock_2 = LatencySocket()
        await hub_2.register(ws_id, sock_2)

        # Warm-up
        await hub_1.publish(ws_id, {"type": "warmup"})
        for _ in range(50):
            if sock_2.events:
                break
            await asyncio.sleep(0.01)
        sock_2.events.clear()

        latencies_ms: list[float] = []
        for i in range(30):
            t0 = time.perf_counter()
            await hub_1.publish(ws_id, {"type": "chat.message", "seq": i})
            while len(sock_2.events) <= i:
                await asyncio.sleep(0.0005)
            t1, _ = sock_2.events[i]
            latencies_ms.append((t1 - t0) * 1000.0)

        results["chat_pubsub_latency"] = summarize(latencies_ms)

        # Distributed presence consistency across two instances
        p_store_1 = RedisPresenceStore(REDIS_URL)
        p_store_2 = RedisPresenceStore(REDIS_URL)
        await p_store_1.connect()
        await p_store_2.connect()
        p_svc_1 = PresenceService(p_store_1, ttl_seconds=45)
        p_svc_2 = PresenceService(p_store_2, ttl_seconds=45)
        p_hub_1 = PresenceHub(bus_1)
        p_hub_2 = PresenceHub(bus_2)
        await p_hub_1.start()
        await p_hub_2.start()

        p_sock_2 = LatencySocket()
        await p_hub_2.register(ws_id, p_sock_2)

        sid_1, _ = await p_svc_1.join(
            workspace_id=ws_id,
            user_id="11111111-1111-1111-1111-111111111111",
            username="alice",
        )
        _, members_2 = await p_svc_2.join(
            workspace_id=ws_id,
            user_id="22222222-2222-2222-2222-222222222222",
            username="bob",
        )
        await p_hub_2.publish_snapshot(ws_id, [m.model_dump(mode="json") for m in members_2])
        for _ in range(50):
            if p_sock_2.events:
                break
            await asyncio.sleep(0.01)
        results["presence_consistent_count_both_online"] = len(
            p_sock_2.events[-1][1]["members"]
        )

        remaining = await p_svc_1.leave(ws_id, sid_1)
        await p_hub_1.publish_snapshot(ws_id, [m.model_dump(mode="json") for m in remaining])
        for _ in range(50):
            if len(p_sock_2.events) >= 2:
                break
            await asyncio.sleep(0.01)
        results["presence_consistent_count_after_leave"] = len(
            p_sock_2.events[-1][1]["members"]
        )

        # Redis disconnection & recovery test
        redis_proc.terminate()
        redis_proc.wait(timeout=5)
        await asyncio.sleep(0.3)

        t_restart = time.perf_counter()
        redis_proc = start_redis(REDIS_PORT, tmp_dir)

        recovered = False
        sock_2.events.clear()
        deadline = time.perf_counter() + 6.0
        while time.perf_counter() < deadline:
            try:
                await hub_1.publish(ws_id, {"type": "after_redis_recovery"})
                await asyncio.sleep(0.1)
                if any(
                    ev[1].get("type") == "after_redis_recovery" for ev in sock_2.events
                ):
                    recovered = True
                    break
            except Exception:
                await asyncio.sleep(0.1)

        results["redis_disconnect_recovery"] = {
            "recovered": recovered,
            "recovery_time_ms": round((time.perf_counter() - t_restart) * 1000.0, 1),
        }

        await p_hub_1.close()
        await p_hub_2.close()
        await p_store_1.close()
        await p_store_2.close()
        await hub_1.close()
        await hub_2.close()
        await bus_1.close()
        await bus_2.close()
    finally:
        for proc in (backend_1, backend_2, redis_proc):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
        shutil.rmtree(tmp_dir, ignore_errors=True)

    return results


if __name__ == "__main__":
    output = asyncio.run(run_benchmarks())
    print(json.dumps(output, indent=2))
