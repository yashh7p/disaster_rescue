#!/usr/bin/env python3
"""
Lightweight concurrent load test (#37) for FloodRescue API.
Usage: python tests/load/load_test.py --url http://localhost:8000 --requests 50 --concurrency 10
"""
import argparse
import concurrent.futures
import time
import urllib.request


def _hit(url: str) -> tuple[int, float]:
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            return resp.status, (time.perf_counter() - t0) * 1000.0
    except Exception:
        return 0, (time.perf_counter() - t0) * 1000.0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8000/health")
    parser.add_argument("--requests", type=int, default=40)
    parser.add_argument("--concurrency", type=int, default=8)
    args = parser.parse_args()

    t_start = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as ex:
        results = list(ex.map(lambda _: _hit(args.url), range(args.requests)))
    total_s = time.perf_counter() - t_start

    ok = [lat for code, lat in results if 200 <= code < 300]
    ok.sort()
    p95 = ok[int(len(ok) * 0.95)] if ok else 0.0
    print(f"Completed {len(results)} requests in {total_s:.2f}s | ok={len(ok)} | p95={p95:.1f}ms")


if __name__ == "__main__":
    main()
