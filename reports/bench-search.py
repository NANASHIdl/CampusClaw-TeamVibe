"""Measure keyword search on a local CampusClaw deployment with seed data."""

import argparse
import asyncio
import json
import math
import os
import sys
from pathlib import Path
from time import perf_counter
from urllib.parse import urlparse

import httpx
from dotenv import dotenv_values


async def run(base_url: str) -> None:
    settings = dotenv_values(Path(__file__).resolve().parents[1] / ".env")
    credentials = {
        field: os.getenv(key) or settings.get(key)
        for field, key in (
            ("email", "SEED_STUDENT_EMAIL"),
            ("password", "SEED_STUDENT_PASSWORD"),
        )
    }
    if not all(credentials.values()):
        raise SystemExit("本机 .env 缺少预置学生账号配置")

    concurrency = 20
    requests_per_worker = 50
    latencies: list[float] = []
    failures: list[str] = []
    limits = httpx.Limits(
        max_connections=concurrency, max_keepalive_connections=concurrency
    )

    async with httpx.AsyncClient(
        base_url=base_url, limits=limits, timeout=10, trust_env=False
    ) as client:
        login = await client.post("/api/v1/auth/login", json=credentials)
        if login.status_code != 200 or login.json().get("code") != 0:
            raise SystemExit(f"预置学生登录失败，HTTP {login.status_code}")

        async def search() -> None:
            started = perf_counter()
            try:
                response = await client.get(
                    "/api/v1/search", params={"q": "递归树", "mode": "keyword"}
                )
                response.raise_for_status()
                result = response.json()
                titles = [item["title"] for item in result["data"]["hits"]]
                if (
                    result["code"] != 0
                    or not titles
                    or any(title.startswith("B 班") for title in titles)
                ):
                    failures.append("响应缺少本班命中或出现他班资料")
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
                failures.append(type(error).__name__)
            finally:
                latencies.append((perf_counter() - started) * 1000)

        await asyncio.gather(*(search() for _ in range(concurrency)))
        if failures:
            raise SystemExit(f"预热失败 {len(failures)} 次，请检查测试环境")
        latencies.clear()

        async def worker() -> None:
            for _ in range(requests_per_worker):
                await search()

        started = perf_counter()
        await asyncio.gather(*(worker() for _ in range(concurrency)))
        elapsed = perf_counter() - started

    latencies.sort()
    count = len(latencies)
    result = {
        "concurrency": concurrency,
        "requests": count,
        "failures": len(failures),
        "elapsed_s": round(elapsed, 3),
        "successful_requests_per_s": round((count - len(failures)) / elapsed, 2),
        "p50_ms": round(latencies[math.ceil(count * 0.50) - 1], 2),
        "p95_ms": round(latencies[math.ceil(count * 0.95) - 1], 2),
    }
    sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    args = parser.parse_args()
    target = urlparse(args.base_url)
    if target.scheme not in {"http", "https"} or target.hostname not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:
        parser.error("--base-url 必须指向本机验收环境")
    asyncio.run(run(args.base_url))
