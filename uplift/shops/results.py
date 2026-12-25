"""Measure what a campaign really did, after it ran.

A plan holds back a random share of the customers it chose (the comparison group). After
the campaign the shop uploads who bought. Because the held-back customers were picked at
random from the same chosen customers, the only systematic difference between them and the
customers who got the discount is the discount itself, so:

    measured uplift     = purchase rate (sent a discount) - purchase rate (held back)
    extra orders        = measured uplift x customers sent a discount
    measured profit     = extra orders x order value x margin
                          - discount paid on every order from a discounted customer
                          - contact cost x customers sent a discount

The 95% interval comes from a bootstrap: resample both groups with replacement 2,000
times and recompute. If the interval includes 0, the campaign hasn't shown an effect
yet (often just too few customers), and the page says so instead of claiming a result.
These are measured numbers from the shop's own campaign, unlike the plan's estimates.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .spec import as_binary, slug

N_BOOT = 2000
OUTCOME_HINTS = ("bought", "purchased", "purchase", "converted", "conversion", "ordered", "order", "buy", "sale")


def guess_columns(df: pd.DataFrame) -> dict:
    """Which column names the customer and which says whether they bought."""
    cols = list(df.columns)
    id_col = next((c for c in cols if "id" in slug(c).split("_") or slug(c) in {"id", "email", "customer"}), None)
    outcome = next((c for h in OUTCOME_HINTS for c in cols if c != id_col and h in slug(c)), None)
    return {"id_column": id_col, "outcome_column": outcome}


def measure(assignments: pd.DataFrame, results: pd.DataFrame, id_column: str, outcome_column: str,
            contact_cost: float, positive_value=None, seed: int = 0) -> dict:
    """`assignments`: the saved plan (customer, decision, uplift, order_value, discount, margin).
    `results`: the shop's file after the campaign (one row per customer)."""
    if id_column not in results or outcome_column not in results:
        raise ValueError("pick the customer column and the bought column")
    bought = results[[id_column, outcome_column]].copy()
    bought["customer"] = bought[id_column].astype(str).str.strip()
    y = pd.to_numeric(bought[outcome_column], errors="coerce")
    if y.isna().all() or positive_value is not None:
        y = as_binary(bought[outcome_column], positive_value)
    bought["bought"] = (y > 0).astype(float).where(y.notna())
    bought = bought.dropna(subset=["bought"]).drop_duplicates("customer")

    a = assignments.copy()
    a["customer"] = a["customer"].astype(str).str.strip()
    m = a.merge(bought[["customer", "bought"]], on="customer", how="left")
    # A planned customer missing from the results file didn't buy (the usual export lists buyers only)
    # if the file has no "no" rows at all; otherwise they're unknown and left out.
    lists_buyers_only = bool((bought["bought"] == 1).all())
    if lists_buyers_only:
        m["bought"] = m["bought"].fillna(0.0)
    m = m.dropna(subset=["bought"])

    sent = m[m["decision"] == "Send discount"]
    held = m[m["decision"] == "Hold back (comparison)"]
    skipped = m[m["decision"] == "Skip"]
    out = {"matched": int(len(m)), "planned": int(len(a)), "lists_buyers_only": lists_buyers_only,
           "groups": {name: {"customers": int(len(g)), "bought": int(g["bought"].sum()),
                             "rate": float(g["bought"].mean()) if len(g) else None}
                      for name, g in (("sent", sent), ("held_back", held), ("skipped", skipped))},
           "predicted_uplift": float(sent["uplift"].mean()) if len(sent) else None}
    if len(sent) < 1 or len(held) < 1:
        out["status"] = "no_comparison"
        return out

    def effect(ys, yh):
        lift = ys.mean() - yh.mean()
        extra = lift * len(ys)
        ov, mg, dc = sent["order_value"].mean(), sent["margin"].mean(), sent["discount"].mean()
        profit = extra * ov * mg - ys.sum() * ov * dc - contact_cost * len(ys)
        return lift, extra, profit

    ys, yh = sent["bought"].to_numpy(), held["bought"].to_numpy()
    lift, extra, profit = effect(ys, yh)
    rng = np.random.default_rng(seed)
    boot = np.array([effect(rng.choice(ys, len(ys)), rng.choice(yh, len(yh))) for _ in range(N_BOOT)])
    lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
    out.update({
        "uplift": float(lift), "uplift_ci": [float(lo[0]), float(hi[0])],
        "extra_orders": float(extra), "extra_orders_ci": [float(lo[1]), float(hi[1])],
        "profit": float(profit), "profit_ci": [float(lo[2]), float(hi[2])],
        "status": "worked" if lo[2] > 0 else "lost_money" if hi[2] < 0 else "not_clear_yet",
    })
    return out
