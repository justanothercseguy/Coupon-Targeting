"""Export everything the website needs as static JSON (web/public/data/).
The site then runs entirely in the browser; only "Score a customer" calls the API.

Usage: python -m uplift.pipeline.export_web
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from uplift.data.datasets import load, make_synthetic
from uplift.data.split import split_indices, stratified_split
from uplift.models import ResponseModel, XLearner
from uplift.pipeline.registry import Registry
from uplift.serving import score_frame

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "web" / "public" / "data"
R = ROOT / "results"


def jload(p):
    return json.loads(Path(p).read_text())


def _clean(obj):
    """JSON has no NaN: turn non-finite floats into null (e.g. a decile bin
    that ended up with no treated or no control rows because of tied scores)."""
    if isinstance(obj, float):
        return obj if np.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    return obj


def dump(name, obj):
    OUT.mkdir(parents=True, exist_ok=True)
    text = json.dumps(_clean(obj), separators=(",", ":"), allow_nan=False)
    (OUT / name).write_text(text)
    print(name, f"{(OUT / name).stat().st_size / 1024:.0f} KB")


def r4(a):
    return np.round(np.asarray(a, float), 4).tolist()


# ---------------------------------------------------------------- campaign replay
def export_replay(n_dots=600, budget_share=0.2, seed=7):
    """Synthetic customers whose TRUE behaviour with and without a coupon is known.

    Each customer gets one fixed "buying mood" u ~ U(0,1) and buys without a coupon if
    u < mu0, with a coupon if u < mu1. Using the same u for both worlds means a coupon
    can only ever flip a customer one way, as in the four-group picture:
      persuadable (0 -> 1), sure thing (1 -> 1), lost cause (0 -> 0), sleeping dog (1 -> 0).
    """
    cfg = yaml.safe_load((ROOT / "configs" / "synthetic.yaml").read_text())
    data = make_synthetic(**{**cfg["data"], "effect_scale": 4.0})
    train, test = stratified_split(data, cfg["test_size"], seed=cfg["seed"])
    p = cfg["model_params"]
    resp = ResponseModel(seed=0, **p).fit(train.X, train.t, train.y).predict_uplift(test.X)
    upl = XLearner(seed=0, **p).fit(train.X, train.t, train.y).predict_uplift(test.X)
    mu0, mu1 = test.mu0, test.mu0 + test.tau
    rng = np.random.default_rng(seed)
    u = rng.random(len(test))
    y0, y1 = (u < mu0).astype(int), (u < mu1).astype(int)

    # Expected results on ALL synthetic test customers (stable numbers for the page).
    def expected(score, share):
        top = np.argsort(-score)[: int(len(score) * share)]
        return {"targeted": int(len(top)), "extra_orders": float(test.tau[top].sum()),
                "orders_with_coupon": float(mu1[top].sum()),
                "orders_anyway": float(mu0[top].sum())}
    summary = {"n_customers": int(len(test)), "budget_share": budget_share,
               "buy_likelihood": expected(resp, budget_share),
               "uplift": expected(upl, budget_share)}

    idx = np.sort(rng.choice(len(test), n_dots, replace=False))
    rank = lambda s: (-s[idx]).argsort().argsort()  # 0 = best within the dots shown
    dots = {"y0": y0[idx].tolist(), "y1": y1[idx].tolist(),
            "rank_buy_likelihood": rank(resp).tolist(), "rank_uplift": rank(upl).tolist()}
    groups = np.select([(y0[idx] == 0) & (y1[idx] == 1), (y0[idx] == 1) & (y1[idx] == 1),
                        (y0[idx] == 1) & (y1[idx] == 0)],
                       ["persuadable", "sure_thing", "sleeping_dog"], "lost_cause")
    dots["group_counts"] = pd.Series(groups).value_counts().to_dict()
    dump("replay.json", {"dots": dots, "summary": summary, "effect_scale": 4.0,
                         "assumptions": {"margin_per_order": 30, "coupon_value": 5,
                                         "contact_cost": 0.1},
                         "note": "Synthetic data: true effects are known because we generated them. "
                                 "Effects are 4x the size used in the experiments so they are visible."})


# ---------------------------------------------------------------- beat the model
def export_hillstrom():
    """Held-out Hillstrom customers (Women's email vs no email, outcome = visit) with
    readable features, real outcome, real treatment and the model's uplift score."""
    from sklift.datasets import fetch_hillstrom
    cfg = yaml.safe_load((ROOT / "configs" / "hillstrom_visit.yaml").read_text())
    data = load(cfg["dataset"], **cfg["data"])
    tr, te = split_indices(data.t, data.y, cfg["test_size"], cfg["seed"])
    model = XLearner(seed=0, **cfg["model_params"]).fit(
        data.X.iloc[tr], data.t[tr], data.y[tr])
    score = model.predict_uplift(data.X.iloc[te])
    raw = fetch_hillstrom(data_home=str(ROOT / "data"), target_col="visit")
    keep = raw.treatment.isin(["Womens E-Mail", "No E-Mail"]).to_numpy()
    df = raw.data.loc[keep].reset_index(drop=True).iloc[te]
    dump("hillstrom.json", {
        "columns": {"recency": df.recency.astype(int).tolist(),
                    "history": df.history.round(0).astype(int).tolist(),
                    "mens": df.mens.astype(int).tolist(), "womens": df.womens.astype(int).tolist(),
                    "zip_code": df.zip_code.tolist(), "newbie": df.newbie.astype(int).tolist(),
                    "channel": df.channel.tolist(),
                    "t": data.t[te].tolist(), "y": data.y[te].tolist(), "score": r4(score)},
        "n": int(len(te)), "outcome": "visit within two weeks",
        "treatment": "Women's email vs no email",
        "note": "Held-out customers from a real randomized email experiment (Hillstrom/MineThatData)."})


# ---------------------------------------------------------------- proof
def export_proof():
    runs = {"criteo_full_visit": "Criteo, visit (14.0M users)",
            "criteo_full_conversion": "Criteo, conversion (14.0M users)",
            "hillstrom_visit_seeds": "Hillstrom, visit (42.7k users)",
            "synthetic_seeds": "Synthetic (true effects known)"}
    out = {}
    for run, label in runs.items():
        s = jload(R / run / "summary.json")
        models = {}
        for m, v in s["models"].items():
            seed0 = jload(R / run / "seed0" / f"{m}.json")
            models[m] = {k: v[k] for k in ("qini", "auuc", "uplift_at_10", "uplift_at_20", "uplift_at_30")}
            if "pehe" in v:
                models[m]["pehe"] = v["pehe"]
            models[m]["curve"] = seed0["qini_curve"]
            models[m]["deciles"] = {k: seed0["deciles"][k] for k in ("bin", "predicted_uplift", "actual_uplift")}
        entry = {"label": label, "n_total": s["n_total"], "outcome_rate": s["outcome_rate"],
                 "treated_share": s["treated_share"], "models": models}
        if (R / run / "paired.json").exists():
            entry["paired"] = jload(R / run / "paired.json")
        out[run] = entry
    out["crosscheck"] = {k: jload(R / k / "crosscheck.json") for k in ("hillstrom_visit", "synthetic")
                         if (R / k / "crosscheck.json").exists()}
    out["business"] = {k: {kk: jload(R / k / "business.json")[kk] for kk in ("assumptions", "budgets")}
                       for k in ("criteo_full_visit", "criteo_full_conversion")}
    dump("proof.json", out)


# ---------------------------------------------------------------- score + built
def export_production(n_customers=40):
    model, card = Registry().load()
    cfg = card["config"]
    data = load(cfg["dataset"], **cfg["data"])
    _, te = split_indices(data.t, data.y, cfg["test_size"], cfg["seed"])
    pick = np.random.default_rng(1).choice(te, 2000, replace=False)
    X = data.X.iloc[pick].reset_index(drop=True)
    scored = score_frame(model, card["decision_rules"], X)
    # show a mix of segments, not 40 lost causes
    order = scored.groupby("segment", group_keys=False).apply(lambda g: g.head(n_customers // 4)).index
    customers = [{"id": int(pick[i]), "features": {k: round(float(v), 4) for k, v in X.iloc[i].items()},
                  "precomputed": {k: (round(float(v), 5) if isinstance(v, (float, np.floating)) else
                                      (bool(v) if isinstance(v, (bool, np.bool_)) else v))
                                  for k, v in scored.iloc[i].items()}} for i in order]
    dump("customers.json", {"model": card["ref"], "customers": customers,
                            "note": "Held-out Criteo test users (never seen in training)."})
    runs = {p.stem: jload(p) for p in sorted((R / "batch_runs").glob("*.json"))}
    dump("built.json", {"card": {k: card[k] for k in ("ref", "created_at", "git_commit", "metrics",
                                                      "decision_rules", "data", "note")},
                        "latency": jload(R / "api_latency.json"), "batch": runs})


# ---------------------------------------------------------------- dashboard
def export_dashboard():
    """Numbers for the dashboard home page. Real = measured on held-out test data or by
    the batch run; simulated = from the business layer's stated assumptions."""
    reg = Registry()
    _, card = reg.load()
    biz = jload(R / "criteo_full_visit" / "business.json")
    runs = {p.stem: jload(p) for p in sorted((R / "batch_runs").glob("*.json"))}
    full, seg = runs["full_w4"], runs["full_w4_segments"]
    at10 = biz["budgets"]["0.1"]["choices"]
    models = []
    for v in reg.manifest()["versions"]:
        c = json.loads((reg.root / v["ref"] / "card.json").read_text())
        models.append({"ref": c["ref"], "dataset": c["data"]["name"], "created_at": c["created_at"],
                       "headline": c["metrics"]["headline"], "n_fit": c["data"]["n_fit"],
                       "production": v["ref"] == reg.production_ref(),
                       "target_share": c["decision_rules"]["target_share"]})
    curves = {m: {"share": biz["curves"][m]["share"], "profit": r4(biz["curves"][m]["profit"])}
              for m in ("x_learner", "response", "random") if m in biz["curves"]}
    dump("dashboard.json", {
        "model": card["ref"],
        "real": {"customers_scored": full["rows"], "coupon_share": seg["send_coupon"],
                 "holdout_share": seg["holdout"], "batch_seconds": full["wall_seconds"],
                 "rows_per_second": full["rows_per_second"], "workers": full["workers"],
                 "test_uplift_at_10": card["metrics"]["uplift_at_10"], "test_qini": card["metrics"]["qini"],
                 "n_test": card["data"]["n_test"], "segments": seg["segments"],
                 # same test customers, X-learner vs buy-likelihood targeting (paired bootstrap)
                 "paired_uplift_at_10": jload(R / "criteo_full_visit" / "paired.json")
                 ["x_learner_minus_response"]["uplift_at_10"]},
        "simulated": {"assumptions": biz["assumptions"], "budget_share": 0.1,
                      "x_learner": {k: at10["x_learner"][k] for k in ("extra_outcomes", "profit", "wasted_share")},
                      "response": {k: at10["response"][k] for k in ("extra_outcomes", "profit", "wasted_share")},
                      "curves": curves},
        "models": models,
        "batch_runs": [{"run_id": k, "rows": v["rows_scored_this_run"], "workers": v["workers"],
                        "seconds": v["wall_seconds"], "rows_per_second": v["rows_per_second"]}
                       for k, v in runs.items() if v.get("wall_seconds")],
    })


if __name__ == "__main__":
    export_replay()
    export_hillstrom()
    export_proof()
    export_production()
    export_dashboard()
