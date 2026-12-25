"""From model output to a decision a shop can act on, with the reasons.

Uplift alone isn't enough to decide: a coupon costs money every time it is used,
including by people who would have bought anyway. So the decision is based on the
expected profit of sending, per customer:

    extra profit   = uplift x order value x margin       (purchases the coupon caused)
    coupon cost    = P(buy with coupon) x order value x discount   (paid on every use)
    expected gain  = extra profit - coupon cost - cost of contacting them

    send if expected gain > 0 AND uplift is within the shop's budget (top share).

All money here is an estimate from the shop's own settings, not a measured result.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .spec import FeatureSpec


def economics(uplift: float, p1: float, order_value: float, margin: float, discount: float,
              contact_cost: float) -> dict:
    extra = uplift * order_value * margin
    cost = p1 * order_value * discount
    return {"extra_profit": extra, "coupon_cost": cost, "contact_cost": contact_cost,
            "expected_gain": extra - cost - contact_cost}


HARM = -0.005   # an estimated drop of more than half a point counts as "better left alone"


def segment(uplift: float, p0: float, rules: dict) -> str:
    """Estimated customer type (like uplift/serving.py on Criteo, but a tiny negative
    estimate is treated as noise rather than as 'contact puts them off')."""
    if uplift >= rules["target_threshold"]:
        return "persuadable"
    if uplift < HARM:
        return "sleeping_dog"
    if p0 >= rules["sure_thing_cutoff"]:
        return "sure_thing"
    return "lost_cause"


def drivers(model, spec: FeatureSpec, row: dict, top: int = 3) -> list[dict]:
    """What moved this customer's uplift: for each detail that was given, put back the
    typical customer's value and see how much the prediction changes. Model-agnostic
    and easy to check; it describes the model, not proven causes."""
    given = [f for f in spec.fields if not _missing(row.get(f.name))]
    if not given:
        return []
    rows = [row] + [{**row, f.name: f.typical} for f in given]
    tau = model.predict_uplift(spec.encode(pd.DataFrame(rows)))
    out = []
    for f, t in zip(given, tau[1:]):
        effect = float(tau[0] - t)
        if abs(effect) >= 0.001:
            out.append({"field": f.name, "label": f.label or f.name, "value": row[f.name], "effect": effect})
    return sorted(out, key=lambda d: -abs(d["effect"]))[:top]


def _missing(v) -> bool:
    return v is None or v == "" or (isinstance(v, float) and math.isnan(v))


def decide(model, card: dict, row: dict, offer: dict | None = None) -> dict:
    """Score one customer for one shop. `row` uses the shop's own column names;
    anything left out is treated as unknown. `offer` can override the shop's settings."""
    spec = FeatureSpec.from_json(card["spec"])
    settings = {**card["settings"], **(offer or {})}
    # Some shops record offer details as model inputs, in percent (e.g. discount_pct).
    # If the form gave that column, it sets the money settings; otherwise the shop's
    # setting fills the column, so the model and the money always use the same offer.
    for key, col in card.get("offer_columns", {}).items():
        if not _missing(row.get(col)):
            settings[key] = float(row[col]) / 100
        else:
            row = {**row, col: settings[key] * 100}
    X = spec.encode(pd.DataFrame([row]))
    tau = float(model.predict_uplift(X)[0])
    p0 = float(model.predict_outcomes(X)[0][0])
    # The X-learner's uplift comes from its own effect models, not from the difference of
    # its two outcome models, so the two needn't agree. Show one consistent story:
    # P(buy with coupon) = P(buy without) + uplift, kept between 0 and 1.
    p1 = min(max(p0 + tau, 0.0), 1.0)
    order_value = row.get(card.get("order_value_column") or "", None)
    order_value = settings["order_value"] if _missing(order_value) else float(order_value)
    money = economics(tau, p1, order_value, settings["margin"], settings["discount"], settings["contact_cost"])
    rules = card["decision_rules"]
    in_budget = tau >= rules["target_threshold"]
    send = bool(money["expected_gain"] > 0 and in_budget)

    known = [f for f in spec.fields if not _missing(row.get(f.name))]
    important = card.get("important_fields", [])
    unknown_important = [f for f in important if _missing(row.get(f))]
    reasons = []
    if not in_budget:
        reasons.append(f"Uplift is below the budget cut-off ({rules['target_threshold'] * 100:.1f} pts, "
                       f"the top {rules['target_share'] * 100:.0f}% of customers).")
    if money["expected_gain"] <= 0:
        reasons.append("The coupon is expected to cost more than the extra purchases earn.")
    if settings["discount"] >= settings["margin"]:
        reasons.append("The discount is at least as big as the margin, so every coupon sale loses money.")
    if len(unknown_important) >= max(2, len(important) // 2):
        reasons.append("Little is known about this customer, so the estimate is close to the average customer.")
    return {
        "uplift": tau, "p_without_coupon": p0, "p_with_coupon": p1,
        "segment": segment(tau, p0, rules), "send_coupon": send, "in_budget": bool(in_budget),
        "money": {k: round(v, 2) for k, v in money.items()}, "order_value": order_value,
        "drivers": drivers(model, spec, {k: row.get(k) for k in [f.name for f in spec.fields]}),
        "notes": reasons, "details_given": len(known), "details_total": len(spec.fields),
        "trust": card["trust"]["level"], "simulated": card.get("simulated", False),
    }


def budget_rules(model, X_cal: pd.DataFrame, target_share: float, sure_thing_share: float = 0.2) -> dict:
    tau = model.predict_uplift(X_cal)
    p0, _ = model.predict_outcomes(X_cal)
    return {"target_share": target_share,
            "target_threshold": float(np.quantile(tau, 1 - target_share)),
            "sure_thing_share": sure_thing_share,
            "sure_thing_cutoff": float(np.quantile(p0, 1 - sure_thing_share)),
            "calibration_rows": int(len(X_cal))}
