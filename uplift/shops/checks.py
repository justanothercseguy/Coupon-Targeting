"""Can uplift be learned from this shop's data? Checked BEFORE any training.

Uplift = P(buy | coupon) - P(buy | no coupon). To learn it, the data must contain
comparable people with and without a coupon. That fails in four common ways:

  1. no uncontacted group          -> nothing to compare against      (blocked)
  2. too few people or purchases   -> differences are mostly noise     (blocked)
  3. coupons not given at random   -> e.g. only loyal customers got one,
                                      so "coupon" and "loyal" are mixed up (blocked)
  4. small or unbalanced but usable -> results are shown with a warning

When the data can't support a model, the honest answer is a small random test, so the
checks also return a test plan: how many customers to put in each group.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import cross_val_predict

MIN_PER_GROUP = 500          # customers in the smaller group
MIN_OUTCOMES_PER_GROUP = 30  # purchases in each group
SMD_WARN = 0.10              # standardized mean difference: the usual balance rule of thumb
AUC_BLOCK = 0.60             # if features predict who got a coupon this well, it wasn't random


def random_test_plan(base_rate: float, detect_pts: float = 0.02, power_z: float = 0.84, alpha_z: float = 1.96) -> dict:
    """Customers per group for a random test that can detect `detect_pts` of uplift
    (two-sided 5% test, 80% power, normal approximation for two proportions)."""
    p = min(max(base_rate, 0.01), 0.99)
    n = math.ceil((alpha_z + power_z) ** 2 * 2 * p * (1 - p) / detect_pts ** 2)
    return {"per_group": n, "detect_pts": detect_pts, "base_rate": round(p, 4),
            "text": (f"Send a coupon to {n:,} randomly chosen customers and hold back another {n:,} "
                     f"(choose who gets one by coin flip, not by who seems likely to buy). "
                     f"That is enough to detect a {detect_pts * 100:.0f}-point lift on a {p * 100:.1f}% purchase rate.")}


def balance(X: pd.DataFrame, t: np.ndarray) -> dict:
    """Largest standardized mean difference between coupon and no-coupon groups."""
    Xt, Xc = X[t == 1], X[t == 0]
    pooled = np.sqrt((Xt.var() + Xc.var()) / 2).replace(0, np.nan)
    smd = ((Xt.mean() - Xc.mean()).abs() / pooled).dropna()
    if smd.empty:
        return {"max_smd": 0.0, "worst": None}
    return {"max_smd": float(smd.max()), "worst": str(smd.idxmax())}


def predictability(X: pd.DataFrame, t: np.ndarray, seed: int = 0) -> float:
    """Cross-validated AUC of predicting coupon from the features. About 0.5 = random."""
    Xf = X.fillna(X.median()).fillna(0)
    if Xf.shape[1] == 0:
        return 0.5
    n = min(len(Xf), 50_000)
    idx = np.random.default_rng(seed).choice(len(Xf), n, replace=False)
    Xs = (Xf.iloc[idx] - Xf.iloc[idx].mean()) / Xf.iloc[idx].std().replace(0, 1)
    p = cross_val_predict(LogisticRegression(max_iter=500), Xs, t[idx], cv=3, method="predict_proba")[:, 1]
    return float(roc_auc_score(t[idx], p))


def check(X: pd.DataFrame, t: np.ndarray, y: np.ndarray) -> dict:
    """Returns {"status": "ok" | "warn" | "blocked", "items": [...], "test_plan": {...}}."""
    items = []

    def add(level, title, detail):
        items.append({"level": level, "title": title, "detail": detail})

    n, n_t = len(t), int(t.sum())
    n_c = n - n_t
    base = float(y[t == 0].mean()) if n_c else float(y.mean()) if n else 0.05
    plan = random_test_plan(base)

    if n_t == 0 or n_c == 0:
        add("blocked", "No comparison group",
            "Everyone in the file got the same treatment, so there is no way to see what the coupon changed.")
        return {"status": "blocked", "items": items, "test_plan": plan, "n": n, "n_treated": n_t, "n_control": n_c}

    y_t, y_c = int(y[t == 1].sum()), int(y[t == 0].sum())
    if min(n_t, n_c) < MIN_PER_GROUP or min(y_t, y_c) < MIN_OUTCOMES_PER_GROUP:
        add("blocked", "Not enough data",
            f"{n_t:,} customers with a coupon ({y_t:,} bought) and {n_c:,} without ({y_c:,} bought). "
            f"At least {MIN_PER_GROUP:,} customers and {MIN_OUTCOMES_PER_GROUP} purchases in each group are needed.")
    else:
        add("ok", "Enough data", f"{n_t:,} with a coupon ({y_t:,} bought), {n_c:,} without ({y_c:,} bought).")

    auc = predictability(X, t)
    bal = balance(X, t)
    if auc >= AUC_BLOCK:
        add("blocked", "Coupons don't look random",
            f"Customer details predict who got a coupon (AUC {auc:.2f}; random would be about 0.50). "
            f"Biggest difference: {bal['worst']}. The model can't separate the coupon's effect from who was picked.")
    elif bal["max_smd"] > SMD_WARN:
        add("warn", "Groups are slightly unbalanced",
            f"'{bal['worst']}' differs between the groups (standardized difference {bal['max_smd']:.2f}). "
            "Results may be a little off.")
    else:
        add("ok", "Coupons look random", f"Details don't predict who got a coupon (AUC {auc:.2f}).")

    share = n_t / n
    if share < 0.05 or share > 0.95:
        add("warn", "Very uneven groups", f"{share * 100:.0f}% got a coupon; the smaller group limits accuracy.")

    status = "blocked" if any(i["level"] == "blocked" for i in items) else \
        "warn" if any(i["level"] == "warn" for i in items) else "ok"
    return {"status": status, "items": items, "test_plan": plan, "n": n, "n_treated": n_t,
            "n_control": n_c, "treatment_auc": round(auc, 3), "max_smd": round(bal["max_smd"], 3)}
