"""Turn model outputs into what a marketer acts on: uplift, segment, decision.
Shared by the API and batch scoring so both always give the same answer.

Segments are ESTIMATES from two model outputs, not facts about a person (nobody is
observed both with and without a coupon):
    predicted uplift tau(x) and baseline P(buy without coupon) p0(x).
    tau >= target_threshold                 -> "persuadable"   (send coupon)
    tau < 0                                 -> "sleeping_dog"  (contact may hurt)
    p0 >= sure_thing_cutoff                 -> "sure_thing"    (buys anyway)
    otherwise                               -> "lost_cause"    (unlikely either way)
Thresholds come from score quantiles on a calibration slice of the training data
(see uplift/pipeline/train_final.py).
"""
from __future__ import annotations

import numpy as np
import pandas as pd



def score_frame(model, rules: dict, X: pd.DataFrame) -> pd.DataFrame:
    tau = model.predict_uplift(X)
    p0, p1 = model.predict_outcomes(X)
    segment = np.select(
        [tau >= rules["target_threshold"], tau < 0, p0 >= rules["sure_thing_cutoff"]],
        ["persuadable", "sleeping_dog", "sure_thing"], default="lost_cause")
    return pd.DataFrame({"uplift": tau, "p_without_coupon": p0, "p_with_coupon": p1,
                         "segment": segment, "send_coupon": segment == "persuadable"})
