"""Config -> load data -> stratified split -> train every model -> evaluate on the
held-out test set -> write results JSON, decile CSVs and a Qini plot.

Usage:  python -m uplift.pipeline.run_experiment configs/criteo_dev.yaml

Every number in docs/RESULTS.md comes from the JSON this script writes.
"""
from __future__ import annotations

import json
import platform
import sys
import time
from pathlib import Path

import numpy as np
import yaml

from uplift.data.datasets import load
from uplift.data.split import stratified_split
from uplift.metrics.bootstrap import bootstrap_metrics
from uplift.metrics.curves import qini_curve
from uplift.metrics.ranking import decile_table, pehe
from uplift.models import MODELS


def evaluate(y, score, t, n_boot: int, seed: int, ks=(0.1, 0.2, 0.3)) -> dict:
    """Point estimate + 95% bootstrap interval for Qini, AUUC and uplift@k.

    Uses the same (fast, presorted) bootstrap as the staged runner, so both
    scripts report identical numbers for identical predictions."""
    return bootstrap_metrics(y, score, t, n_boot=n_boot, ks=ks, seed=seed)


def _downsample_curve(x, v, points=200):
    idx = np.unique(np.linspace(0, len(x) - 1, points).astype(int))
    return {"n": x[idx].tolist(), "value": np.round(v[idx], 4).tolist()}


def run(cfg: dict, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    seed = cfg.get("seed", 0)
    data = load(cfg["dataset"], **cfg.get("data", {}))
    train, test = stratified_split(data, cfg.get("test_size", 0.3), seed)

    result = {
        "config": cfg,
        "env": {"python": platform.python_version(), "machine": platform.machine()},
        "data": {
            "name": data.name, "n_total": len(data), "n_train": len(train), "n_test": len(test),
            "treated_share": data.treated_share, "outcome_rate": float(data.y.mean()),
            # Average treatment effect on the test set: the uplift of couponing EVERYONE.
            "test_ate": float(test.y[test.t == 1].mean() - test.y[test.t == 0].mean()),
        },
        "models": {},
    }
    curves = {}
    for name in cfg["models"]:
        params = {**cfg.get("model_params", {}), **cfg.get("per_model", {}).get(name, {})}
        model = MODELS[name](seed=seed, **params)
        t0 = time.perf_counter()
        model.fit(train.X, train.t, train.y)
        fit_s = time.perf_counter() - t0
        score = model.predict_uplift(test.X)
        r = {"fit_seconds": round(fit_s, 2)}
        r.update(evaluate(test.y, score, test.t, cfg.get("n_boot", 200), seed))
        if test.tau is not None:
            r["pehe"] = pehe(test.tau, score)
        dec = decile_table(test.y, score, test.t)
        dec.to_csv(out_dir / f"deciles_{name}.csv", index=False)
        r["deciles"] = dec[["bin", "predicted_uplift", "actual_uplift"]].round(5).to_dict("list")
        x, v = qini_curve(test.y, score, test.t)
        curves[name] = (x, v)
        r["qini_curve"] = _downsample_curve(x, v)
        result["models"][name] = r
        q = r["qini"]
        print(f"{name:22s} qini={q['estimate']:.4f} [{q['ci_low']:.4f}, {q['ci_high']:.4f}]"
              f"  fit={fit_s:.1f}s", flush=True)

    (out_dir / "results.json").write_text(json.dumps(result, indent=2))
    _plot(curves, out_dir / "qini.png", result["data"]["name"])
    return result


def _plot(curves, path, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 5))
    for name, (x, v) in curves.items():
        ax.plot(x / x[-1], v, label=name, lw=1.6)
    end = next(iter(curves.values()))
    ax.plot([0, 1], [0, end[1][-1]], "k--", lw=1, label="random (diagonal)")
    ax.set_xlabel("share of test users targeted (sorted by model score)")
    ax.set_ylabel("Qini: incremental conversions")
    ax.set_title(f"Qini curves, held-out test set ({title})")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    cfg_path = Path(sys.argv[1])
    cfg = yaml.safe_load(cfg_path.read_text())
    run(cfg, Path("results") / cfg_path.stem)
