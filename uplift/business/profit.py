"""Business layer: profit curves, a budget optimiser and wasted coupons.

EVERYTHING HERE IS A SIMULATION under stated assumptions. The inputs are real
(held-out randomized-trial data and model scores); the money is not.

How profit is estimated without seeing anyone both ways
--------------------------------------------------------
Target the top share q of customers by a model's score (n people). Inside that slice,
randomization gives us both
    r_T = conversion rate of treated people   (what happens if we coupon them)
    r_C = conversion rate of control people   (what happens if we don't)
So, for the n people we target, the expected effects of couponing them are
    extra orders            = n * (r_T - r_C)
    coupons redeemed        = n * r_T          (everyone who buys with a coupon uses it)
    redeemed but wasted     = n * r_C          (would have bought anyway: sure things)
and the profit compared with couponing nobody is
    profit = value * n * (r_T - r_C)  -  coupon_cost * n * r_T  -  contact_cost * n
The wasted-coupon share is r_C / r_T: of the coupons redeemed in the slice, the share
estimated to go to people who would have bought anyway. It is a slice-level estimate:
no individual can be labelled a sure thing.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from uplift.metrics.curves import SortedScores, _counts


@dataclass(frozen=True)
class Assumptions:
    value_per_extra_outcome: float   # margin of one extra order (or value of one extra visit)
    cost_per_responder: float        # coupon value, paid on every redeemed coupon (0 for visits)
    cost_per_contact: float          # sending cost per targeted customer
    scale_to: int = 1_000_000        # report numbers per this many customers
    label: str = "SIMULATED: illustrative units, not real business results"


def profit_curve(y, t, score, a: Assumptions, shares=None) -> dict:
    """Profit and its parts at each targeted share q (top q by score)."""
    shares = np.linspace(0.001, 1.0, 1000) if shares is None else np.asarray(shares)
    n, n_t, n_c, y_t, y_c = _counts(y, t, None, SortedScores(score))
    N = n[-1]
    # cumulative counts at the tie-block end at or after each share's cut-off
    idx = np.minimum(np.searchsorted(n, shares * N, side="left"), len(n) - 1)
    r_t = y_t[idx] / np.maximum(n_t[idx], 1)
    r_c = y_c[idx] / np.maximum(n_c[idx], 1)
    k = a.scale_to * shares  # customers targeted, per scale_to customers
    extra = k * (r_t - r_c)
    redeemed = k * r_t
    wasted = k * r_c
    spend = a.cost_per_responder * redeemed + a.cost_per_contact * k
    profit = a.value_per_extra_outcome * extra - spend
    return {"share": shares, "targeted": k, "extra_outcomes": extra, "redeemed": redeemed,
            "wasted_redeemed": wasted,
            "wasted_share": np.divide(r_c, r_t, out=np.zeros_like(r_t), where=r_t > 0),
            "spend": spend, "profit": profit}


def best_under_budget(curve: dict, budget: float) -> dict:
    """Budget optimiser: among targeting shares whose spend fits the budget, pick the
    one with the highest profit. If nothing is profitable, the answer is to target 0."""
    ok = curve["spend"] <= budget
    if not ok.any() or curve["profit"][ok].max() <= 0:
        return {"share": 0.0, "targeted": 0.0, "extra_outcomes": 0.0, "spend": 0.0,
                "profit": 0.0, "wasted_share": 0.0}
    i = np.flatnonzero(ok)[np.argmax(curve["profit"][ok])]
    return {k: float(v[i]) for k, v in curve.items()}


def with_holdout(choice: dict, holdout_share: float = 0.05) -> dict:
    """Keep a random holdout that is never targeted, even if the model says to.
    It costs a little profit (the holdout's share of it), and buys an always-valid
    randomized comparison: after launch, targeted vs holdout keeps measuring the real
    effect, which the model's own (non-random) choices can no longer do."""
    keep = 1 - holdout_share
    out = {k: v * keep if k in ("targeted", "extra_outcomes", "spend", "profit") else v
           for k, v in choice.items()}
    out["holdout_share"] = holdout_share
    out["profit_given_up_for_measurement"] = choice["profit"] * holdout_share
    return out


def assumptions_dict(a: Assumptions) -> dict:
    return asdict(a)
