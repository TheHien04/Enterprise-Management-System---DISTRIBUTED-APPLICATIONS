#!/usr/bin/env python3
"""Bounded, read-only concurrency check for the locations API on a local stack."""

from __future__ import annotations

import argparse
import asyncio
import os
import statistics
import time
from urllib.parse import urlsplit

import httpx


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, int((len(ordered) - 1) * fraction)))]


async def run(args: argparse.Namespace) -> int:
    host = (urlsplit(args.base_url).hostname or "").lower()
    if not args.allow_remote and host not in {"localhost", "127.0.0.1", "::1"}:
        raise SystemExit(
            "Remote load is disabled. Use a local URL or pass --allow-remote intentionally."
        )
    token = args.token or os.environ.get("UDPT_BEARER_TOKEN", "")
    if not token:
        raise SystemExit("Set UDPT_BEARER_TOKEN or pass --token; the value is never printed.")

    semaphore = asyncio.Semaphore(args.concurrency)
    latencies: list[float] = []
    statuses: list[int] = []
    errors = 0
    endpoint = f"{args.base_url.rstrip('/')}/api/v1/operations/locations"
    params = {"country_code": "VN", "q": "Ho Chi Minh City", "function": "4", "limit": "50"}

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(10.0),
        headers={"Authorization": f"Bearer {token}"},
    ) as client:

        async def request_once() -> None:
            nonlocal errors
            async with semaphore:
                started = time.perf_counter()
                try:
                    response = await client.get(endpoint, params=params)
                    latencies.append((time.perf_counter() - started) * 1000)
                    statuses.append(response.status_code)
                    if response.status_code != 200:
                        errors += 1
                except httpx.HTTPError:
                    latencies.append((time.perf_counter() - started) * 1000)
                    statuses.append(0)
                    errors += 1

        start = time.perf_counter()
        if args.duration_seconds:
            deadline = time.perf_counter() + args.duration_seconds
            issue_lock = asyncio.Lock()
            issued = 0

            async def worker() -> None:
                nonlocal issued
                while True:
                    async with issue_lock:
                        if time.perf_counter() >= deadline or issued >= args.max_requests:
                            return
                        issued += 1
                    await request_once()

            await asyncio.gather(*(worker() for _ in range(args.concurrency)))
        else:
            await asyncio.gather(*(request_once() for _ in range(args.requests)))
        elapsed = time.perf_counter() - start

    completed_requests = len(latencies)
    error_rate = errors / completed_requests if completed_requests else 0.0
    print(
        f"requests={completed_requests} concurrency={args.concurrency} "
        f"elapsed_s={elapsed:.2f} duration_target_s={args.duration_seconds or 'fixed-count'}"
    )
    print(f"success={completed_requests - errors} errors={errors} error_rate={error_rate:.3%}")
    if not completed_requests:
        print("No requests completed")
        return 1
    print(
        f"rps={completed_requests / elapsed:.2f} p50_ms={statistics.median(latencies):.1f} "
        f"p95_ms={percentile(latencies, 0.95):.1f} p99_ms={percentile(latencies, 0.99):.1f}"
    )
    if errors or percentile(latencies, 0.95) > args.max_p95_ms:
        return 1
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-url", default=os.environ.get("UDPT_GATEWAY_URL", "http://localhost:8080")
    )
    parser.add_argument(
        "--token", help="Bearer token; prefer UDPT_BEARER_TOKEN environment variable"
    )
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument(
        "--duration-seconds",
        type=int,
        default=0,
        help="Generate read-only load for 1..300 seconds instead of a fixed request count",
    )
    parser.add_argument("--max-requests", type=int, default=10_000)
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--max-p95-ms", type=float, default=500)
    parser.add_argument(
        "--allow-remote", action="store_true", help="Explicitly permit a non-local target"
    )
    args = parser.parse_args()
    if (
        args.requests < 1
        or args.requests > 10_000
        or args.max_requests < 1
        or args.max_requests > 10_000
        or not 0 <= args.duration_seconds <= 300
        or (args.duration_seconds and args.max_requests < args.concurrency)
        or args.concurrency < 1
        or args.concurrency > 100
    ):
        parser.error(
            "requests/max-requests must be 1..10000, duration-seconds 0..300, "
            "and concurrency 1..100"
        )
    raise SystemExit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
