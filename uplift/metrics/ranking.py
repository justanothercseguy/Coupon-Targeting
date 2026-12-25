"""Uplift at k and the decile table: the most business-readable checks."""
from __future__ import annotations

import numpy as np
import pandas as pd


def uplift_at_k(y, score, t, k: float = 0.1) -> float:
    """Actual uplift among the top k share of people ranked by score:
        conversion rate of treated in top k  -  conversion rate of control in top k.
    (scikit-uplift calls this strategy="overall".)"""
    y, score, t = map(np.asarray, (y, score, t))
    n_top = int(len(y) * k)
    # Ties at the cut-off have no natural order. We break them the same way as
    # scikit-uplift (stable ascending sort, then reversed) so results are comparable.
    top = np.argsort(score, kind="mergesort")[::-1][:n_top]
    yt, tt = y[top], t[top]
    if tt.sum() == 0 or (1 - tt).sum() == 0:
        raise ValueError("top-k slice has no treated or no control rows; use a bigger k")
    return float(yt[tt == 1].mean() - yt[tt == 0].mean())


def decile_table(y, score, t, n_bins: int = 10) -> pd.DataFrame:
    """Sort people into n_bins equal groups by predicted uplift (bin 1 = highest).
    Per bin, compare the mean PREDICTED uplift with the ACTUAL treated-minus-control
    conversion rate. A trustworthy model: the two columns line up and decrease."""
    y, score, t = map(np.asarray, (y, score, t))
    order = np.argsort(-score, kind="mergesort")
    bins = np.empty(len(y), dtype=int)
    bins[order] = np.arange(len(y)) * n_bins // len(y) + 1
    df = pd.DataFrame({"bin": bins, "y": y, "t": t, "pred": score})
    rows = []
    for b, g in df.groupby("bin"):
        tr, ct = g[g.t == 1], g[g.t == 0]
        rows.append({
            "bin": b, "n": len(g), "n_treated": len(tr), "n_control": len(ct),
            "predicted_uplift": g.pred.mean(),
            "treated_rate": tr.y.mean() if len(tr) else np.nan,
            "control_rate": ct.y.mean() if len(ct) else np.nan,
        })
    out = pd.DataFrame(rows)
    out["actual_uplift"] = out.treated_rate - out.control_rate
    return out


def pehe(tau_true, tau_pred) -> float:
    """Precision in Estimating Heterogeneous Effects: RMSE between true and estimated
    individual uplift. Only computable on synthetic data, where tau_true is known."""
    tau_true, tau_pred = np.asarray(tau_true, float), np.asarray(tau_pred, float)
    return float(np.sqrt(np.mean((tau_true - tau_pred) ** 2)))
