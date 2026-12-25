"""Cross-check (milestone 2): our S-, T-learner and class transformation vs
scikit-uplift's SoloModel, TwoModels and ClassTransformation, same base learner,
same split, same seed. Similar Qini scores = our implementations are sane.
The X-learner is checked against CausalML's BaseXClassifier when causalml is
installed (it is optional: pip install causalml).

scikit-uplift's ClassTransformation assumes a 50/50 trial (no weights), so on an
unbalanced trial we also expect OUR weighted version to differ from it; that gap is
the point of the weights.

Usage: python -m uplift.pipeline.crosscheck configs/hillstrom_visit.yaml
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import yaml
from sklift.models import ClassTransformation as SkCT
from sklift.models import SoloModel, TwoModels

from uplift.data.datasets import load
from uplift.data.split import stratified_split
from uplift.metrics.curves import qini_coefficient
from uplift.models import ClassTransformation, SLearner, TLearner, XLearner
from uplift.models.base import make_classifier, make_regressor


def main(cfg_path: Path):
    cfg = yaml.safe_load(cfg_path.read_text())
    seed, params = cfg.get("seed", 0), cfg.get("model_params", {})
    tr, te = stratified_split(load(cfg["dataset"], **cfg.get("data", {})),
                              cfg.get("test_size", 0.3), seed)
    clf = lambda: make_classifier("lgbm", seed, **params)
    pairs = {
        "s_learner": (SLearner(seed=seed, **params), SoloModel(clf())),
        "t_learner": (TLearner(seed=seed, **params),
                      TwoModels(clf(), clf(), method="vanilla")),
        "class_transformation": (ClassTransformation(seed=seed, **params), SkCT(clf())),
    }
    out = {}
    for name, (ours, lib) in pairs.items():
        ours.fit(tr.X, tr.t, tr.y)
        lib.fit(tr.X, tr.y, tr.t)
        q_ours = qini_coefficient(te.y, ours.predict_uplift(te.X), te.t)
        q_lib = qini_coefficient(te.y, lib.predict(te.X), te.t)
        out[name] = {"ours": q_ours, "scikit_uplift": q_lib}
        print(f"{name:22s} ours={q_ours:.4f}  scikit-uplift={q_lib:.4f}")

    # X-learner vs CausalML, same base learners and the same known propensity.
    try:
        from causalml.inference.meta import BaseXClassifier
    except ImportError:
        print("causalml not installed: skipping the X-learner cross-check")
    else:
        e = float(tr.t.mean())
        ours = XLearner(seed=seed, propensity=e, **params).fit(tr.X, tr.t, tr.y)
        lib = BaseXClassifier(outcome_learner=clf(),
                              effect_learner=make_regressor("lgbm", seed, **params))
        lib.fit(tr.X.values, tr.t, tr.y, p=np.full(len(tr.t), e))
        q_ours = qini_coefficient(te.y, ours.predict_uplift(te.X), te.t)
        q_lib = qini_coefficient(te.y, lib.predict(te.X.values, p=np.full(len(te.t), e)).ravel(), te.t)
        out["x_learner"] = {"ours": q_ours, "causalml": q_lib}
        print(f"{'x_learner':22s} ours={q_ours:.4f}  causalml={q_lib:.4f}")
    dest = Path("results") / cfg_path.stem / "crosscheck.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
