"""Batch scoring: score millions of customers in chunks, in parallel, resumably.

How it works
  1. Split the customer table into fixed-size chunks (row ranges).
  2. A pool of worker processes scores chunks independently. Each worker loads the
     production model once, reads only its rows (memory-mapped .npy, so no worker
     holds the whole table), and writes one Parquet file per chunk.
  3. A chunk's file is written to a temp name and renamed when complete, so a crash
     never leaves a half-written chunk. Re-running the same run id skips finished
     chunks: the job is resumable and idempotent.
  4. A manifest records model version, rows, wall time and throughput.

Each worker runs LightGBM single-threaded: with N processes, N single-threaded
workers beat N processes fighting over every core.

Usage:
  python -m batch.score_all --features data/criteo_full_cache/X.npy --workers 4
  python -m batch.score_all --features ... --workers 1 --limit 2000000 --run-id w1
"""
from __future__ import annotations

import argparse
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
_W: dict = {}  # per-worker cache: model, card, memmap


def _init_worker(registry: str, features_path: str):
    from uplift.pipeline.registry import Registry
    model, card = Registry(registry).load()
    for sub in ("mu0_", "mu1_", "tau0_", "tau1_"):
        if hasattr(model, sub):
            getattr(model, sub).set_params(n_jobs=1)
    _W.update(model=model, card=card, X=np.load(features_path, mmap_mode="r"))


def _score_chunk(task: dict) -> dict:
    from uplift.serving import score_frame
    out = Path(task["out"])
    if out.exists():
        return {**task, "skipped": True, "seconds": 0.0}
    t0 = time.perf_counter()
    X = pd.DataFrame(np.asarray(_W["X"][task["start"]:task["stop"]]),
                     columns=_W["card"]["features"])
    s = score_frame(_W["model"], _W["card"]["decision_rules"], X)
    row_id = np.arange(task["start"], task["stop"])
    s.insert(0, "row_id", row_id)
    # Random holdout: never targeted, whatever the model says. After launch, comparing
    # holdout vs everyone else is the only clean measure of real impact, because the
    # model's own choices are not random. Assignment is a fixed hash of the customer id,
    # so the same customer stays in (or out of) the holdout on every run.
    s["holdout"] = in_holdout(row_id, task["holdout_share"])
    s["send_coupon"] = s["send_coupon"] & ~s["holdout"]
    tmp = out.with_suffix(".tmp")
    s.to_parquet(tmp, index=False)
    os.replace(tmp, out)  # atomic: the chunk exists completely or not at all
    return {**task, "skipped": False, "seconds": time.perf_counter() - t0}


def in_holdout(ids: np.ndarray, share: float, salt: int = 20261224) -> np.ndarray:
    """Deterministic pseudo-random bucket per id: (id * odd constant + salt) mod 2^32,
    then compare with share * 2^32. Same id -> same answer, about `share` of ids True."""
    h = (ids.astype(np.uint64) * np.uint64(2654435761) + np.uint64(salt)) % np.uint64(2**32)
    return h < np.uint64(int(share * 2**32))


def plan(n_rows: int, chunk_rows: int, out_dir: Path, holdout_share: float = 0.05) -> list[dict]:
    return [{"chunk": i, "start": s, "stop": min(s + chunk_rows, n_rows),
             "out": str(out_dir / f"part-{i:05d}.parquet"), "holdout_share": holdout_share}
            for i, s in enumerate(range(0, n_rows, chunk_rows))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", required=True)
    ap.add_argument("--registry", default=str(ROOT / "models" / "registry"))
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--chunk-rows", type=int, default=250_000)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--holdout-share", type=float, default=0.05)
    a = ap.parse_args()

    from uplift.pipeline.registry import Registry
    ref = Registry(a.registry).production_ref()
    n = np.load(a.features, mmap_mode="r").shape[0]
    n = min(n, a.limit) if a.limit else n
    run_id = a.run_id or time.strftime("%Y%m%d-%H%M%S")
    out_dir = ROOT / "results" / "batch_scores" / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    tasks = plan(n, a.chunk_rows, out_dir, a.holdout_share)

    t0 = time.perf_counter()
    done = []
    with ProcessPoolExecutor(a.workers, initializer=_init_worker,
                             initargs=(a.registry, a.features)) as pool:
        for f in as_completed([pool.submit(_score_chunk, t) for t in tasks]):
            r = f.result()
            done.append(r)
            print(f"chunk {r['chunk']:4d} {'skipped' if r['skipped'] else str(round(r['seconds'], 1)) + 's'}",
                  flush=True)
    wall = time.perf_counter() - t0
    scored = sum(t["stop"] - t["start"] for t in done if not t["skipped"])
    manifest = {"run_id": run_id, "model": ref, "rows": n, "rows_scored_this_run": scored,
                "chunks": len(tasks), "chunk_rows": a.chunk_rows, "workers": a.workers,
                "wall_seconds": round(wall, 1),
                "rows_per_second": round(scored / wall) if scored else None,
                "cpu_count": os.cpu_count(), "holdout_share": a.holdout_share}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
