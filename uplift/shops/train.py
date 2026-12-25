"""Train one shop's uplift model from its own past campaign, and register it.

Input: a table with one row per customer from a past campaign:
    customer details (any columns) + who got a coupon + who bought.
Steps:
  1. Read the coupon and purchase columns as 1/0, learn the feature spec.
  2. Run the data checks (uplift/shops/checks.py). If they block, stop: no model is
     better than a confident wrong one. The result carries a random-test plan instead.
  3. 70/30 split (stratified on coupon x purchase), 10% of training kept for calibration.
  4. Fit an X-learner (our own, uplift/models/x_learner.py) on LightGBM.
  5. Evaluate on the held-out 30%: Qini and uplift in the top 10/20/30% with 95%
     bootstrap intervals. Trust level = whether the Qini interval is above 0
     (the model ranks better than random on customers it never saw).
  6. Register model + card (spec, settings, checks, metrics) in the model registry and
     add the shop to models/registry/shops.json.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from uplift.data.split import split_indices
from uplift.metrics.bootstrap import bootstrap_metrics
from uplift.models import XLearner
from uplift.pipeline.registry import DEFAULT_DIR, Registry

from .checks import check
from .decide import budget_rules
from .spec import FeatureSpec, as_binary, slug

DEFAULT_SETTINGS = {"order_value": 50.0, "margin": 0.30, "discount": 0.10, "contact_cost": 0.05,
                    "budget_share": 0.30, "currency": ""}
MAX_ROWS = 500_000


def lgbm_params(n: int) -> dict:
    """Smaller data -> simpler trees, so the model doesn't memorise noise."""
    return dict(n_estimators=200, learning_rate=0.05, num_leaves=15 if n > 20_000 else 7,
                min_child_samples=max(20, min(500, n // 200)))


def importance(model, spec: FeatureSpec, X_rows: pd.DataFrame, raw_rows: list[dict]) -> dict:
    """Average size of each detail's effect on predicted uplift over sample customers
    (same 'put back the typical value' idea as decide.drivers)."""
    names = [f.name for f in spec.fields]
    batch = []
    for r in raw_rows:
        batch.append(r)
        batch += [{**r, f.name: f.typical} for f in spec.fields]
    tau = model.predict_uplift(spec.encode(pd.DataFrame(batch))).reshape(len(raw_rows), len(names) + 1)
    effect = np.abs(tau[:, :1] - tau[:, 1:]).mean(axis=0)
    return dict(sorted(zip(names, effect.round(5).tolist()), key=lambda kv: -kv[1]))


def train_shop(df: pd.DataFrame, mapping: dict, settings: dict, name: str, *,
               registry: Path | str = DEFAULT_DIR, simulated: bool = False, field_meta: dict | None = None,
               offer_columns: dict | None = None, order_value_column: str | None = None,
               profiles: list[dict] | None = None, description: str = "", seed: int = 0,
               owner: str | None = None, taken: set | None = None) -> dict:
    """`owner`: the account that added the shop (only they can see it). `taken`: shop ids
    already used elsewhere (the built-in shops), so ids stay unique across both lists."""
    t0 = time.perf_counter()
    settings = {**DEFAULT_SETTINGS, **{k: v for k, v in (settings or {}).items() if v is not None}}
    df = df.head(MAX_ROWS)
    t = as_binary(df[mapping["treatment"]], mapping.get("treated_value"))
    y = as_binary(df[mapping["outcome"]], mapping.get("positive_value"))
    keep = t.notna() & y.notna()
    df, t, y = df[keep].reset_index(drop=True), t[keep].to_numpy(int), y[keep].to_numpy(int)

    spec = FeatureSpec.infer(df, mapping["features"])
    X = spec.encode(df)
    checks = check(X, t, y)
    if checks["status"] == "blocked":
        return {"status": "blocked", "checks": checks}

    train_idx, test_idx = split_indices(t, y, 0.3, seed=seed)
    sub_t, sub_y = t[train_idx], y[train_idx]
    fit_pos, cal_pos = split_indices(sub_t, sub_y, 0.1, seed=seed + 100)
    fit_idx, cal_idx = train_idx[fit_pos], train_idx[cal_pos]
    model = XLearner(seed=seed, **lgbm_params(len(fit_idx))).fit(X.iloc[fit_idx], t[fit_idx], y[fit_idx])

    score = model.predict_uplift(X.iloc[test_idx])
    boot = bootstrap_metrics(y[test_idx], score, t[test_idx], n_boot=100, seed=seed)
    q = boot["qini"]
    reliable = q["ci_low"] > 0 and checks["status"] == "ok"
    trust = {"level": "reliable" if reliable else "weak",
             "text": ("The model ranks held-out customers better than random (Qini 95% interval above 0)."
                      if reliable else
                      "The model can't be shown to beat random targeting on held-out customers. "
                      "Use its scores with care, or run a bigger random test." if q["ci_low"] <= 0 else
                      "The model beats random on held-out customers, but the data checks raised a warning.")}

    # Field layout for the form: given labels/groups win, otherwise the 5 details that
    # move uplift the most are "essential" and the rest go under "more".
    sample = np.random.default_rng(seed).choice(test_idx, min(300, len(test_idx)), replace=False)
    raw = df.iloc[sample][[f.name for f in spec.fields]].to_dict("records")
    imp = importance(model, spec, X.iloc[sample], raw)
    top = [k for k in imp][:5]
    for f in spec.fields:
        meta = (field_meta or {}).get(f.name, {})
        f.group = meta.get("group", "essential" if f.name in top else "more")
        f.label = meta.get("label", f.label)
        f.help = meta.get("help", f.help)
        for key in ("low", "high", "options"):
            if key in meta:
                setattr(f, key, meta[key])

    if profiles is None:  # real rows from the shop's own data, details only
        pick = np.random.default_rng(seed + 1).choice(test_idx, min(6, len(test_idx)), replace=False)
        profiles = [{"name": f"Customer {i + 1} from your data",
                     "values": {k: (None if pd.isna(v) else v) for k, v in df.iloc[j][[f.name for f in spec.fields]].items()}}
                    for i, j in enumerate(pick)]

    metrics = {k: v for k, v in boot.items() if k != "auuc"}
    metrics["headline"] = (f"qini={q['estimate']:.4f} [{q['ci_low']:.4f}, {q['ci_high']:.4f}], "
                           f"uplift@10={boot['uplift_at_10']['estimate'] * 100:.2f} pts")
    description = description or f"Added from a past campaign of {len(df):,} customers ({t.mean() * 100:.0f}% got a coupon)."
    card = {
        "shop": {"name": name, "description": description}, "simulated": simulated,
        "spec": spec.to_json(), "settings": settings, "mapping": mapping,
        "offer_columns": offer_columns or {}, "order_value_column": order_value_column,
        "important_fields": top, "importance": imp, "profiles": _jsonable(profiles),
        "checks": checks, "trust": trust, "metrics": metrics,
        "decision_rules": budget_rules(model, X.iloc[cal_idx], settings["budget_share"]),
        "data": {"n_rows": len(df), "n_fit": len(fit_idx), "n_calibration": len(cal_idx), "n_test": len(test_idx),
                 "treated_share": float(t.mean()), "purchase_rate": float(y.mean())},
        "fit_seconds": round(time.perf_counter() - t0, 1),
        "note": ("SIMULATED data: illustrates the method, not a real shop's results." if simulated else
                 "Trained on this shop's own past campaign. Offline estimate, not a measured business result."),
    }
    reg = Registry(registry)
    shop_id = unique_id(reg.root, slug(name), taken)
    ref = reg.register(f"shop_{shop_id}", model, card)
    write_sample_list(reg.root / ref, df, mapping, seed, drop=list((offer_columns or {}).values()))
    entry = {"id": shop_id, "name": name, "ref": ref, "simulated": simulated,
             "trust": trust["level"], "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    add_to_index(reg.root, {**entry, "owner": owner} if owner else entry)
    return {"status": "trained", "id": shop_id, "ref": ref, "checks": checks, "trust": trust, "metrics": metrics}


def write_sample_list(folder: Path, df: pd.DataFrame, mapping: dict, seed: int = 0, n: int = 2000,
                      drop: list | None = None) -> None:
    """Save up to 2,000 customers' details (no coupon, purchase or offer columns) next to
    the model, so 'Plan a campaign' can be tried without uploading a list."""
    drop = {mapping["treatment"], mapping["outcome"], "true_uplift", *(drop or [])}
    cols = [c for c in df.columns if c not in drop]
    df.sample(min(n, len(df)), random_state=seed)[cols].to_csv(Path(folder) / "sample_customers.csv", index=False)


def _jsonable(obj):
    return json.loads(json.dumps(obj, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


# -- the list of shops ---------------------------------------------------------------

def index_path(root: Path) -> Path:
    return Path(root) / "shops.json"


def list_shops(root: Path | str = DEFAULT_DIR) -> list[dict]:
    p = index_path(Path(root))
    return json.loads(p.read_text()) if p.exists() else []


def unique_id(root: Path, base: str, also_taken: set | None = None) -> str:
    taken = {s["id"] for s in list_shops(root)} | set(also_taken or ())
    i, sid = 2, base
    while sid in taken:
        sid, i = f"{base}-{i}", i + 1
    return sid


def _write_index(root: Path, shops: list[dict]) -> None:
    tmp = index_path(root).with_suffix(".tmp")
    tmp.write_text(json.dumps(shops, indent=2))
    tmp.replace(index_path(root))


def add_to_index(root: Path, entry: dict) -> None:
    _write_index(Path(root), list_shops(root) + [entry])


def delete_shop(root: Path | str, shop_id: str) -> None:
    """Remove a shop: its entry, every model version, and its sample list."""
    import shutil
    root = Path(root)
    entry = next((s for s in list_shops(root) if s["id"] == shop_id), None)
    if entry is None:
        return
    name = entry["ref"].split("/")[0]
    shutil.rmtree(root / name, ignore_errors=True)
    _write_index(root, [s for s in list_shops(root) if s["id"] != shop_id])
    reg = Registry(root)
    m = reg.manifest()
    m["versions"] = [v for v in m["versions"] if v["name"] != name]
    reg._save_manifest(m)
