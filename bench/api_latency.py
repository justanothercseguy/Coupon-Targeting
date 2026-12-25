"""Measure scoring-API latency end to end (HTTP on localhost, keep-alive client).

Starts uvicorn with the production model, warms up, then times:
  - N single-customer requests, one after another (p50 / p95 / p99 / max)
  - batch requests of 100 and 1,000 customers
Customers are real rows from the Criteo feature table. Writes results/api_latency.json.
Usage: python -m bench.api_latency --features data/criteo_full_cache/X.npy
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def pct(ms):
    ms = np.asarray(ms)
    return {"n": int(len(ms)), "p50_ms": round(float(np.percentile(ms, 50)), 2),
            "p95_ms": round(float(np.percentile(ms, 95)), 2),
            "p99_ms": round(float(np.percentile(ms, 99)), 2),
            "max_ms": round(float(ms.max()), 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", required=True)
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    X = np.load(a.features, mmap_mode="r")
    rng = np.random.default_rng(0)
    rows = [dict(zip([f"f{i}" for i in range(12)], map(float, X[i])))
            for i in rng.choice(X.shape[0], a.n + 2000, replace=False)]

    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "api.main:app", "--port",
                               str(a.port), "--log-level", "warning"], cwd=ROOT)
    try:
        base = f"http://127.0.0.1:{a.port}"
        with httpx.Client(base_url=base, timeout=60) as c:
            for _ in range(120):
                try:
                    health = c.get("/health").json(); break
                except httpx.HTTPError:
                    time.sleep(0.5)
            for r in rows[:100]:  # warm-up
                c.post("/score", json=r)
            single = []
            for r in rows[:a.n]:
                t0 = time.perf_counter(); c.post("/score", json=r).raise_for_status()
                single.append((time.perf_counter() - t0) * 1000)
            batches = {}
            for size in (100, 1000):
                ms = []
                for k in range(30):
                    chunk = rows[(k * size) % len(rows):][:size]
                    t0 = time.perf_counter()
                    c.post("/score/batch", json={"customers": chunk}).raise_for_status()
                    ms.append((time.perf_counter() - t0) * 1000)
                batches[str(size)] = {**pct(ms), "customers_per_second":
                                      round(size / (np.median(ms) / 1000))}
    finally:
        server.terminate(); server.wait()
    out = {"model": health["model"], "single": pct(single), "batch": batches,
           "setup": {"where": "localhost, 1 uvicorn worker, sequential requests, keep-alive",
                     "cpu_count": os.cpu_count(), "python": platform.python_version()}}
    (ROOT / "results" / "api_latency.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
