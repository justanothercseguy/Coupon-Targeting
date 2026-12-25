"""Staged, resumable experiment runner for big data on a small machine.

Stages (each writes JSON files; a stage that already has its file is skipped, so the
script can be killed and restarted at any time and continues where it stopped):

  tune      For each learner, try a small grid of LightGBM settings. Fit on part of
            the TRAINING set and score Qini on a held-out validation slice of the
            training set. The test set is never touched while tuning.
  seed<k>   Re-split the data with seed k, fit every learner on the full training set
            with its tuned settings, evaluate on that seed's test set. Seed 0 also
            gets bootstrap confidence intervals; the spread across seeds shows how
            much results move with a different split and different model randomness.
  summary   Mean and standard deviation across seeds for every metric.

Usage:
  python -m uplift.pipeline.staged_run configs/criteo_full_conversion.yaml [--mirror DIR]
--mirror copies every finished file to a second folder (e.g. a synced/shared drive),
so a machine that stops never loses finished work.
"""
from __future__ import annotations

import argparse
import itertools
import json
import shutil
import time
from pathlib import Path

import numpy as np
import yaml

from uplift.data.datasets import UpliftData, load, take
from uplift.data.split import stratified_split
from uplift.metrics.bootstrap import bootstrap_metrics
from uplift.metrics.curves import qini_coefficient, qini_curve
from uplift.metrics.ranking import decile_table, pehe
from uplift.models import MODELS


class Store:
    """Writes JSON results and mirrors them to a second folder."""

    def __init__(self, root: Path, mirror: Path | None):
        self.root, self.mirror = root, mirror

    def path(self, rel: str) -> Path:
        return self.root / rel

    def has(self, rel: str) -> bool:
        return self.path(rel).exists()

    def read(self, rel: str):
        return json.loads(self.path(rel).read_text())

    def write(self, rel: str, obj) -> None:
        p = self.path(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(obj, indent=2))
        tmp.replace(p)  # atomic: a half-written file is never mistaken for a finished one
        if self.mirror:
            m = self.mirror / rel
            m.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, m)


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def _grid(cfg) -> list[dict]:
    g = cfg["tune"]["grid"]
    keys = list(g)
    return [dict(zip(keys, vals)) for vals in itertools.product(*g.values())] \
        if cfg["tune"].get("product", False) else g["configs"]


def stage_tune(cfg, data: UpliftData, store: Store) -> dict:
    """Pick LightGBM settings per learner using only the seed-0 TRAINING set."""
    base = cfg.get("model_params", {})
    train, _ = stratified_split(data, cfg["test_size"], seed=0)
    n_max = cfg["tune"].get("max_rows")
    if n_max and len(train) > n_max:
        idx = np.sort(np.random.default_rng(0).choice(len(train), n_max, replace=False))
        train = take(train, idx)
    fit, val = stratified_split(train, cfg["tune"].get("val_size", 0.2), seed=1)
    best = {}
    for name in cfg["models"]:
        if name == "random":
            best[name] = {}
            continue
        rel = f"tuning/{name}.json"
        # Incremental: settings already tried (saved earlier) are not re-run, so
        # adding a config to the grid only costs the new config.
        trials = store.read(rel)["trials"] if store.has(rel) else []
        done = [t["params"] for t in trials]
        for params in cfg["tune"]["configs"]:
            p = {**base, **params}
            if p in done:
                continue
            t0 = time.perf_counter()
            model = MODELS[name](seed=0, **p).fit(fit.X, fit.t, fit.y)
            q = qini_coefficient(val.y, model.predict_uplift(val.X), val.t)
            trials.append({"params": p, "val_qini": q,
                           "seconds": round(time.perf_counter() - t0, 1)})
            log(f"tune {name:22s} {params} val_qini={q:.4f}")
            winner = max(trials, key=lambda r: r["val_qini"])
            store.write(rel, {"n_fit": len(fit), "n_val": len(val), "trials": trials,
                              "best_params": winner["params"]})
        best[name] = store.read(rel)["best_params"]
    return best


def stage_seed(cfg, data: UpliftData, store: Store, seed: int, params: dict) -> None:
    train, test = stratified_split(data, cfg["test_size"], seed=seed)
    n_boot = cfg.get("n_boot", 200) if seed == cfg["seeds"][0] else 0
    for name in cfg["models"]:
        rel = f"seed{seed}/{name}.json"
        if store.has(rel):
            continue
        t0 = time.perf_counter()
        model = MODELS[name](seed=seed, **params.get(name, {}))
        model.fit(train.X, train.t, train.y)
        fit_s = time.perf_counter() - t0
        score = model.predict_uplift(test.X)
        r = {"seed": seed, "params": params.get(name, {}), "fit_seconds": round(fit_s, 1),
             "n_train": len(train), "n_test": len(test),
             "test_ate": float(test.y[test.t == 1].mean() - test.y[test.t == 0].mean())}
        if n_boot:
            r["metrics"] = bootstrap_metrics(test.y, score, test.t, n_boot=n_boot, seed=seed)
        else:
            r["metrics"] = {k: {"estimate": v["estimate"]} for k, v in
                            bootstrap_metrics(test.y, score, test.t, n_boot=1).items()}
        if test.tau is not None:
            r["pehe"] = pehe(test.tau, score)
        dec = decile_table(test.y, score, test.t)
        r["deciles"] = dec[["bin", "n_treated", "n_control", "predicted_uplift",
                            "treated_rate", "control_rate", "actual_uplift"]
                           ].round(6).to_dict("list")
        x, v = qini_curve(test.y, score, test.t)
        idx = np.unique(np.linspace(0, len(x) - 1, 201).astype(int))
        r["qini_curve"] = {"share": (x[idx] / x[-1]).round(4).tolist(),
                           "value": v[idx].round(3).tolist()}
        store.write(rel, r)
        q = r["metrics"]["qini"]
        log(f"seed{seed} {name:22s} qini={q['estimate']:.4f}"
            + (f" [{q['ci_low']:.4f}, {q['ci_high']:.4f}]" if "ci_low" in q else "")
            + f" fit={fit_s:.0f}s total={time.perf_counter() - t0:.0f}s")


def stage_summary(cfg, store: Store, data: UpliftData) -> None:
    out = {"dataset": data.name, "n_total": len(data), "treated_share": data.treated_share,
           "outcome_rate": float(data.y.mean()), "seeds": cfg["seeds"], "models": {}}
    for name in cfg["models"]:
        runs = [store.read(f"seed{s}/{name}.json") for s in cfg["seeds"]
                if store.has(f"seed{s}/{name}.json")]
        if not runs:
            continue
        m = {"n_seeds": len(runs), "params": runs[0]["params"]}
        for metric in runs[0]["metrics"]:
            vals = np.array([r["metrics"][metric]["estimate"] for r in runs])
            m[metric] = {"mean": float(vals.mean()),
                         "sd": float(vals.std(ddof=1)) if len(vals) > 1 else None,
                         "per_seed": vals.tolist()}
            first = runs[0]["metrics"][metric]
            if "ci_low" in first:
                m[metric]["seed0_ci"] = [first["ci_low"], first["ci_high"]]
        if "pehe" in runs[0]:
            vals = np.array([r["pehe"] for r in runs])
            m["pehe"] = {"mean": float(vals.mean()), "per_seed": vals.tolist()}
        out["models"][name] = m
    store.write("summary.json", out)
    log("summary written")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--mirror", default=None)
    ap.add_argument("--only", default=None, help="tune | seed<k> | summary")
    a = ap.parse_args()
    cfg_path = Path(a.config)
    cfg = yaml.safe_load(cfg_path.read_text())
    store = Store(Path("results") / cfg_path.stem,
                  Path(a.mirror) / cfg_path.stem if a.mirror else None)
    log(f"loading {cfg['dataset']}")
    data = load(cfg["dataset"], **cfg.get("data", {}))
    log(f"{len(data):,} rows")
    if "tune" in cfg:
        params = stage_tune(cfg, data, store)
    else:
        params = {m: cfg.get("model_params", {}) for m in cfg["models"]}
    if a.only == "tune":
        return
    for s in cfg["seeds"]:
        if a.only in (None, f"seed{s}"):
            stage_seed(cfg, data, store, s, params)
    stage_summary(cfg, store, data)


if __name__ == "__main__":
    main()
