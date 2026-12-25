"""Bootstrap confidence intervals for the headline metrics.

Classic bootstrap: resample the test rows with replacement, recompute the metric,
repeat B times; the 2.5th and 97.5th percentiles of the B values form a 95% interval.

We use the POISSON bootstrap, a standard large-data variant: instead of drawing n rows
with replacement, give every row a random weight w ~ Poisson(1) (how many times it
"appears" in this replicate). For large n this is statistically equivalent, and it has
one big practical advantage: the ranking of rows by score never changes, so we sort
once and each replicate is just a few weighted cumulative sums. On a 4M-row test set
that is the difference between hours and minutes.
"""
from __future__ import annotations

import numpy as np

from .curves import (SortedScores, _counts, _pick_uplift, _qini_values, _uplift_values,
                     _with_origin, normalised_area, perfect_qini_score,
                     perfect_uplift_scores)


class _View:
    """y, t and the treated/control masks reordered once for one sort order."""

    def __init__(self, y, t, ss: SortedScores):
        self.ss, self.y, self.t = ss, y[ss.order], t[ss.order]

    def counts(self, w):
        wo = None if w is None else w[self.ss.order]
        return _counts(self.y, self.t, wo, self.ss, presorted=True), wo


def _uplift_at_k_sorted(v: _View, wo, k):
    """Treated-minus-control rate among the top k share (by weight) of the ranking."""
    wo = np.ones(len(v.y)) if wo is None else wo
    cw = np.cumsum(wo)
    top = cw <= k * cw[-1]
    wt, wc = wo * top * v.t, wo * top * (1 - v.t)
    return float((wt * v.y).sum() / wt.sum() - (wc * v.y).sum() / wc.sum())


def all_metrics(y, t, w, views, ks):
    model, perfect_q, perfect_u = views
    c, wo = model.counts(w)
    cq, _ = perfect_q.counts(w)
    cu, _ = perfect_u[_pick_uplift(y, t, w)].counts(w)
    out = {
        "qini": normalised_area(_with_origin(c[0], _qini_values(*c)),
                                _with_origin(cq[0], _qini_values(*cq))),
        "auuc": normalised_area(_with_origin(c[0], _uplift_values(*c)),
                                _with_origin(cu[0], _uplift_values(*cu))),
    }
    for k in ks:
        out[f"uplift_at_{int(round(k * 100))}"] = _uplift_at_k_sorted(model, wo, k)
    return out


def bootstrap_metrics(y, score, t, n_boot: int = 200, ks=(0.1, 0.2, 0.3),
                      alpha: float = 0.05, seed: int = 0) -> dict:
    """Point estimate + 95% Poisson-bootstrap interval for Qini, AUUC and uplift@k."""
    y, t = np.asarray(y, float), np.asarray(t, float)
    views = (_View(y, t, SortedScores(score)),
             _View(y, t, SortedScores(perfect_qini_score(y, t))),
             tuple(_View(y, t, SortedScores(s)) for s in perfect_uplift_scores(y, t)))
    point = all_metrics(y, t, None, views, ks)
    rng = np.random.default_rng(seed)
    reps = {name: np.empty(n_boot) for name in point}
    for b in range(n_boot):
        w = rng.poisson(1.0, len(y)).astype(float)
        for name, v in all_metrics(y, t, w, views, ks).items():
            reps[name][b] = v
    out = {}
    for name, est in point.items():
        lo, hi = np.quantile(reps[name], [alpha / 2, 1 - alpha / 2])
        out[name] = {"estimate": float(est), "ci_low": float(lo), "ci_high": float(hi),
                     "n_boot": n_boot}
    return out


def paired_bootstrap(y, t, score_a, score_b, n_boot: int = 200, ks=(0.1, 0.2, 0.3),
                     alpha: float = 0.05, seed: int = 0) -> dict:
    """CI on the DIFFERENCE metric(a) - metric(b) on the same test rows.

    Both models are scored on every replicate with the SAME Poisson weights. That is
    what makes it "paired": rows that happen to be easy or hard in a replicate affect
    both models alike, so their shared noise cancels in the difference. Two separate
    intervals that overlap can still give a difference whose interval excludes 0.
    """
    y, t = np.asarray(y, float), np.asarray(t, float)
    perfect_q = _View(y, t, SortedScores(perfect_qini_score(y, t)))
    perfect_u = tuple(_View(y, t, SortedScores(s)) for s in perfect_uplift_scores(y, t))
    va = (_View(y, t, SortedScores(score_a)), perfect_q, perfect_u)
    vb = (_View(y, t, SortedScores(score_b)), perfect_q, perfect_u)
    pa, pb = all_metrics(y, t, None, va, ks), all_metrics(y, t, None, vb, ks)
    rng = np.random.default_rng(seed)
    diffs = {name: np.empty(n_boot) for name in pa}
    for b in range(n_boot):
        w = rng.poisson(1.0, len(y)).astype(float)
        ma, mb = all_metrics(y, t, w, va, ks), all_metrics(y, t, w, vb, ks)
        for name in diffs:
            diffs[name][b] = ma[name] - mb[name]
    out = {}
    for name in pa:
        lo, hi = np.quantile(diffs[name], [alpha / 2, 1 - alpha / 2])
        out[name] = {"a": float(pa[name]), "b": float(pb[name]),
                     "diff": float(pa[name] - pb[name]),
                     "diff_ci_low": float(lo), "diff_ci_high": float(hi),
                     "share_of_replicates_a_wins": float(np.mean(diffs[name] > 0)),
                     "n_boot": n_boot}
    return out
