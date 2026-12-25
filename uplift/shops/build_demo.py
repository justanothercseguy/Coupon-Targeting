"""Create the two built-in shops and the example upload file.

    python -m uplift.shops.build_demo

  1. "Demo store (simulated)": 120,000 simulated customers with 17 signals
     (uplift/shops/simulate.py). Also checks the model against the TRUE uplift,
     which only a simulation can provide.
  2. "Hillstrom email test (real)": the real Hillstrom experiment (women's email vs no
     email, outcome = purchase), trained through exactly the same path as an uploaded shop.
  3. web/public/sample_campaign.csv: a simulated past campaign to try "Add a shop" with.
  4. A first plan for each built-in shop (its sample customer list, budget 500), so the
     dashboard has something to show: models/plans/<shop>.json.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from uplift.data.datasets import DATA_HOME
from uplift.pipeline.registry import DEFAULT_DIR, ROOT, Registry

from .plan import plan, save_latest
from .simulate import DEMO_FIELDS, DEMO_PROFILES, demo_store, sample_campaign
from .spec import FeatureSpec
from .train import list_shops, train_shop


def true_uplift_check(model, card, n: int = 20_000) -> float:
    """Only possible with simulated data: correlation between predicted and TRUE uplift,
    on brand-new simulated customers (seed 1) the model never saw."""
    fresh = demo_store(n, seed=1)
    pred = model.predict_uplift(FeatureSpec.from_json(card["spec"]).encode(fresh))
    return float(np.corrcoef(pred, fresh["true_uplift"])[0, 1])


def build_demo(registry=DEFAULT_DIR):
    df = demo_store()
    features = [c for c in df.columns if c not in {"customer_id", "got_coupon", "bought", "true_uplift"}]
    out = train_shop(
        df, {"treatment": "got_coupon", "outcome": "bought", "features": features},
        {"order_value": 50.0, "margin": 0.50, "discount": 0.10, "contact_cost": 0.05, "budget_share": 0.30},
        "Demo store (simulated)", registry=registry, simulated=True, field_meta=DEMO_FIELDS,
        offer_columns={"discount": "discount_pct", "margin": "margin_pct"},
        order_value_column="avg_order_value", profiles=DEMO_PROFILES,
        description="120,000 simulated customers in a randomized coupon campaign, 17 signals per customer.")
    r = true_uplift_check(*Registry(registry).load(out["ref"]))
    print(out["ref"], out["trust"]["level"], out["metrics"]["headline"], f"corr(pred, true uplift)={r:.3f}")
    return out, r


def build_hillstrom(registry=DEFAULT_DIR):
    from sklift.datasets import fetch_hillstrom  # downloader only

    ds = fetch_hillstrom(data_home=str(DATA_HOME), target_col="conversion")
    df = ds.data.copy()
    df["email"], df["bought"] = ds.treatment, ds.target
    df = df[df["email"].isin(["Womens E-Mail", "No E-Mail"])].reset_index(drop=True)
    df = df.drop(columns=["history_segment"])  # same information as `history`, in bands
    meta = {"recency": {"label": "Months since last purchase", "group": "essential"},
            "history": {"label": "Spent in the past year ($)", "group": "essential"},
            "mens": {"label": "Bought men's items", "group": "essential"},
            "womens": {"label": "Bought women's items", "group": "essential"},
            "newbie": {"label": "New customer (last 12 months)", "group": "essential"},
            "zip_code": {"label": "Area", "group": "more"}, "channel": {"label": "Bought through", "group": "more"}}
    out = train_shop(
        df, {"treatment": "email", "treated_value": "Womens E-Mail", "outcome": "bought",
             "features": ["recency", "history", "mens", "womens", "newbie", "zip_code", "channel"]},
        {"order_value": 110.0, "margin": 0.30, "discount": 0.0, "contact_cost": 0.01, "budget_share": 0.30},
        "Hillstrom email test (real)", registry=registry, field_meta=meta,
        description="Real experiment: 42,693 customers randomly sent a women's-merchandise email or nothing; "
                    "outcome = purchase within two weeks. The 'coupon' here is the email (no discount).")
    print(out.get("ref"), out["status"], out.get("trust", {}).get("level"), out.get("metrics", {}).get("headline"))
    return out


if __name__ == "__main__":
    existing = {s["name"] for s in list_shops()}
    if "Demo store (simulated)" not in existing:
        build_demo()
    if "Hillstrom email test (real)" not in existing:
        build_hillstrom()
    reg = Registry()
    for s in list_shops():
        model, card = reg.load(s["ref"])
        customers = pd.read_csv(reg.root / s["ref"] / "sample_customers.csv")
        save_latest(plan(model, card, customers, budget=500), s["id"], ROOT / "models" / "plans", "sample list")
        print("planned", s["id"])
    path = ROOT / "web" / "public" / "sample_campaign.csv"
    sample_campaign().to_csv(path, index=False)
    print("wrote", path.relative_to(ROOT))
