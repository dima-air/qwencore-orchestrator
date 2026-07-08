"""
@file: smoke_load.py
@description: Лёгкая нагрузка на HTTP API (GET /api/health или /api/ready) без Locust.
@dependencies: httpx (как у backend)
@created: 2026-03-24
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import sys
import time

import httpx

def _percentile_ns(sorted_ns: list[float], p: float) -> float:
    if not sorted_ns:
        return 0.0
    if len(sorted_ns) == 1:
        return sorted_ns[0]
    k = (len(sorted_ns) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_ns) - 1)
    if f == c:
        return sorted_ns[f]
    return sorted_ns[f] + (sorted_ns[c] - sorted_ns[f]) * (k - f)


async def _worker(
    client: httpx.AsyncClient,
    url: str,
    stop_at: float,
    latencies_ns: list[float],
    errors: list[str],
    lock: asyncio.Lock,
) -> None:
    while time.monotonic() < stop_at:
        t0 = time.perf_counter_ns()
        try:
            r = await client.get(url)
            dt = time.perf_counter_ns() - t0
            async with lock:
                if r.is_success:
                    latencies_ns.append(dt)
                else:
                    errors.append(f"HTTP {r.status_code}")
        except Exception as e:
            async with lock:
                errors.append(str(e)[:200])


async def run_smoke(
    *,
    base_url: str,
    path: str,
    workers: int,
    duration_sec: float,
) -> dict[str, Any]:
    url = base_url.rstrip("/") + path
    stop_at = time.monotonic() + max(0.1, duration_sec)
    latencies_ns: list[float] = []
    errors: list[str] = []
    lock = asyncio.Lock()

    async with httpx.AsyncClient(timeout=60.0) as client:
        await asyncio.gather(
            *[
                _worker(client, url, stop_at, latencies_ns, errors, lock)
                for _ in range(max(1, workers))
            ]
        )

    sorted_lat = sorted(latencies_ns)
    ms = [x / 1_000_000.0 for x in sorted_lat]
    ok = len(latencies_ns)
    total_requests = ok + len(errors)
    elapsed = max(duration_sec, 0.1)
    rps = total_requests / elapsed

    return {
        "url": url,
        "ok_requests": ok,
        "failed": len(errors),
        "duration_sec": duration_sec,
        "rps": round(rps, 2),
        "latency_ms_median": round(statistics.median(ms), 3) if ms else 0.0,
        "latency_ms_p95": round(_percentile_ns(sorted_lat, 95.0) / 1_000_000.0, 3) if sorted_lat else 0.0,
        "latency_ms_p99": round(_percentile_ns(sorted_lat, 99.0) / 1_000_000.0, 3) if sorted_lat else 0.0,
        "errors_sample": errors[:5],
    }


def main() -> int:
    p = argparse.ArgumentParser(description="Smoke load: параллельные GET к SmartLMS API.")
    p.add_argument("--base-url", default="http://127.0.0.1:8000", help="База API (без завершающего /)")
    p.add_argument(
        "--path",
        default="/api/health",
        help="Путь (liveness: /api/health; readiness+БД: /api/ready)",
    )
    p.add_argument("--workers", type=int, default=20, help="Число одновременных корутин")
    p.add_argument("--duration", type=float, default=10.0, help="Длительность сек")
    args = p.parse_args()

    try:
        out = asyncio.run(
            run_smoke(
                base_url=args.base_url,
                path=args.path if args.path.startswith("/") else "/" + args.path,
                workers=args.workers,
                duration_sec=args.duration,
            )
        )
    except Exception as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        return 1

    print(f"URL: {out['url']}")
    print(f"Успешных запросов: {out['ok_requests']}, ошибок: {out['failed']}, RPS ~ {out['rps']}")
    print(
        f"Задержка мс: median={out['latency_ms_median']}, p95={out['latency_ms_p95']}, "
        f"p99={out['latency_ms_p99']}"
    )
    if out["errors_sample"]:
        print("Примеры ошибок:", out["errors_sample"])
    return 0 if out["failed"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
