"""Refit chosen learners on one seed's split with their tuned settings and save the
test-set scores, so paired comparisons and the business layer can reuse them without
retraining. Output: results/<run>/scores_seed<k>.npz (git-ignored, large).

Usage: python -m uplift.pipeline.dump_scores configs/criteo_full_visit.yaml --models response x_learner
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import yaml

from uplift.data.datasets import load
from uplift.data.split import stratified_split
from uplift.models import MODELS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--models", nargs="+", default=["random", "response", "s_learner", "x_learner"])
    a = ap.parse_args()
    cfg_path = Path(a.config)
    cfg = yaml.safe_load(cfg_path.read_text())
    run = Path("results") / cfg_path.stem
    out = run / f"scores_seed{a.seed}.npz"
    data = load(cfg["dataset"], **cfg.get("data", {}))
    train, test = stratified_split(data, cfg["test_size"], seed=a.seed)
    arrays = dict(np.load(out)) if out.exists() else {"y": test.y, "t": test.t}
    for name in a.models:
        if name in arrays:
            continue
        # same settings and seed as the staged run, so scores reproduce its metrics
        params = json.loads((run / f"seed{a.seed}" / f"{name}.json").read_text())["params"]
        model = MODELS[name](seed=a.seed, **params).fit(train.X, train.t, train.y)
        arrays[name] = model.predict_uplift(test.X).astype(np.float64)
        np.savez(out, **arrays)
        print(name, "saved", flush=True)


if __name__ == "__main__":
    main()
