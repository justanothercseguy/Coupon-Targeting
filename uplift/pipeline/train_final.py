"""Train the model that gets served, from a config, and register it.

Steps (all seeded, all recorded in the model card):
  1. Load data, make the same seed-0 70/30 split as the experiments.
  2. Carve a 10% CALIBRATION slice out of the training set. The model is fit on the
     other 90%. The calibration slice is only used to turn scores into decisions
     (score quantiles -> targeting threshold, segment cut-offs). It never sees the test
     set, so the test metrics stay honest.
  3. Evaluate on the test set (Qini, uplift@k), and register model + card.

Usage: python -m uplift.pipeline.train_final configs/serve_criteo_visit.yaml
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import yaml

from uplift.data.datasets import load
from uplift.data.split import stratified_split
from uplift.metrics.curves import qini_coefficient
from uplift.metrics.ranking import uplift_at_k
from uplift.models import MODELS
from uplift.pipeline.registry import Registry


def decision_rules(model, X_cal, target_share: float, sure_thing_share: float) -> dict:
    """Cut-offs learned from score quantiles on the calibration slice.

    target_threshold: predicted uplift above which a customer is in the top
        `target_share` (the budget optimiser's choice) -> decision "send coupon".
    sure_thing_cutoff: baseline P(buy without coupon) above which a customer is in the
        top `sure_thing_share` -> likely a "sure thing" if their uplift is not high.
    These are estimates for ranking/segmenting, not facts about any individual.
    """
    tau = model.predict_uplift(X_cal)
    p0, _ = model.predict_outcomes(X_cal)
    return {"target_share": target_share,
            "target_threshold": float(np.quantile(tau, 1 - target_share)),
            "sure_thing_share": sure_thing_share,
            "sure_thing_cutoff": float(np.quantile(p0, 1 - sure_thing_share)),
            "calibration_rows": int(len(X_cal))}


def main(cfg_path: Path):
    cfg = yaml.safe_load(cfg_path.read_text())
    seed = cfg.get("seed", 0)
    data = load(cfg["dataset"], **cfg.get("data", {}))
    train, test = stratified_split(data, cfg["test_size"], seed=seed)
    fit, cal = stratified_split(train, 0.1, seed=seed + 100)
    t0 = time.perf_counter()
    model = MODELS[cfg["model"]](seed=seed, **cfg["params"]).fit(fit.X, fit.t, fit.y)
    fit_s = time.perf_counter() - t0
    rules = decision_rules(model, cal.X, cfg["target_share"], cfg["sure_thing_share"])
    score = model.predict_uplift(test.X)
    metrics = {"qini": qini_coefficient(test.y, score, test.t),
               **{f"uplift_at_{k}": uplift_at_k(test.y, score, test.t, k / 100)
                  for k in (10, 20, 30)}}
    metrics["headline"] = f"qini={metrics['qini']:.4f}, uplift@10={metrics['uplift_at_10']*100:.2f} pts"
    card = {"config": cfg, "features": list(data.X.columns), "fit_seconds": round(fit_s, 1),
            "data": {"name": data.name, "n_fit": len(fit), "n_calibration": len(cal),
                     "n_test": len(test), "treated_share": data.treated_share},
            "metrics": metrics, "decision_rules": rules,
            "note": f"Offline evaluation on a randomized-trial dataset ({cfg['dataset']}). Not a business result."}
    ref = Registry(cfg.get("registry", "models/registry")).register(
        cfg["name"], model, card, promote=cfg.get("promote", True))
    print(ref, metrics["headline"], rules)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
