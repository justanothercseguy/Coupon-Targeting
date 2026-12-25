"""Uplift and Qini curves, AUUC and the Qini coefficient, written from scratch.

The idea in one sentence: sort people by predicted uplift (best first), walk down the
list, and at every cut-off measure the REAL treated-vs-control difference among the
people above the cut-off. Because treatment was randomized, that difference is an
honest estimate of what targeting those people would have achieved.

Notation at a cut-off containing the top n people:
    N_T, N_C : number of treated / control people in the top n
    Y_T, Y_C : number of conversions among them

    uplift curve:  (Y_T/N_T - Y_C/N_C) * n        "extra conversions if we target the top n"
    qini curve:    Y_T - Y_C * N_T / N_C           "treated conversions minus the control
                                                    conversions scaled to the same headcount"

Ties: people with the same score cannot be ordered, so we only evaluate the curve at
the END of each block of equal scores (otherwise the result would depend on row order).
These definitions match scikit-uplift; tests/test_metrics.py checks that.

Every function also accepts optional row weights `w` (default: every row counts once).
The bootstrap uses them: a Poisson bootstrap gives each row a random integer weight
instead of physically resampling rows, which lets us sort once and reuse the order.
"""
from __future__ import annotations

import numpy as np


class SortedScores:
    """Sort order and tie-block ends for one score vector. Computed once, reused for
    the point estimate and every bootstrap replicate (sorting is the expensive part)."""

    def __init__(self, score):
        score = np.asarray(score, float)
        # Stable ascending sort, then reversed: highest score first. Same tie order as
        # scikit-uplift, so curves match theirs exactly.
        self.order = np.argsort(score, kind="mergesort")[::-1]
        s = score[self.order]
        # index of the last row of every block of equal scores
        self.ends = np.r_[np.flatnonzero(np.diff(s)), len(s) - 1]


def _counts(y, t, w, sorted_scores: SortedScores, presorted: bool = False):
    """Cumulative (weighted) n, N_T, N_C, Y_T, Y_C at the end of every tie block.
    presorted=True means y, t, w are already in the sorted order (the bootstrap
    reorders y and t once instead of on every replicate)."""
    o, ends = sorted_scores.order, sorted_scores.ends
    y, t = np.asarray(y, float), np.asarray(t, float)
    if not presorted:
        y, t = y[o], t[o]
        w = None if w is None else np.asarray(w, float)[o]
    w = np.ones_like(y) if w is None else w
    n = np.cumsum(w)[ends]                        # people targeted
    n_t = np.cumsum(w * t)[ends]                  # treated among them
    n_c = n - n_t                                 # control among them
    y_t = np.cumsum(w * y * t)[ends]              # conversions among treated
    y_c = np.cumsum(w * y * (1 - t))[ends]        # conversions among control
    return n, n_t, n_c, y_t, y_c


def _safe_div(a, b):
    return np.divide(a, b, out=np.zeros_like(a, dtype=float), where=b != 0)


def _with_origin(x, v):
    return np.r_[0, x], np.r_[0.0, v]


def _uplift_values(n, n_t, n_c, y_t, y_c):
    return (_safe_div(y_t, n_t) - _safe_div(y_c, n_c)) * n


def _qini_values(n, n_t, n_c, y_t, y_c):
    return y_t - y_c * _safe_div(n_t, n_c)


def uplift_curve(y, score, t, w=None, sorted_scores=None):
    ss = sorted_scores or SortedScores(score)
    c = _counts(y, t, w, ss)
    return _with_origin(c[0], _uplift_values(*c))


def qini_curve(y, score, t, w=None, sorted_scores=None):
    ss = sorted_scores or SortedScores(score)
    c = _counts(y, t, w, ss)
    return _with_origin(c[0], _qini_values(*c))


# ---------------------------------------------------------------------------
# "Perfect" curves: the best ordering possible given the observed outcomes.
# Used only to normalise areas so that 1 = perfect, 0 = random.
# ---------------------------------------------------------------------------

def perfect_qini_score(y, t):
    """Best case: treated converters first (pure gain), control converters last
    (they pull the curve down, so a perfect model leaves them to the end)."""
    y, t = np.asarray(y), np.asarray(t)
    return y * t - y * (1 - t)  # +1 treated converter, 0 non-converter, -1 control converter


def perfect_uplift_scores(y, t):
    """Two candidate ideal orderings for the uplift curve (same construction as
    scikit-uplift); which one applies depends on the counts, see _pick_uplift."""
    y, t = np.asarray(y), np.asarray(t)
    return 2 * (y == t) + y, 2 * (y == t) + t


def _pick_uplift(y, t, w):
    """scikit-uplift's rule: use the y tie-break if control responders outnumber
    treated non-responders, else the t tie-break."""
    w = np.ones(len(y)) if w is None else w
    control_responders = np.sum(w * ((y == 1) & (t == 0)))
    treated_nonresponders = np.sum(w * ((y == 0) & (t == 1)))
    return 0 if control_responders > treated_nonresponders else 1


def perfect_qini_curve(y, t, w=None, sorted_scores=None):
    ss = sorted_scores or SortedScores(perfect_qini_score(y, t))
    return qini_curve(y, None, t, w, ss)


def perfect_uplift_curve(y, t, w=None, sorted_pair=None):
    y, t = np.asarray(y), np.asarray(t)
    pair = sorted_pair or tuple(SortedScores(s) for s in perfect_uplift_scores(y, t))
    return uplift_curve(y, None, t, w, pair[_pick_uplift(y, t, w)])


def _area(x, v):
    """Trapezoid rule: area under a piecewise-linear curve."""
    x, v = np.asarray(x, float), np.asarray(v, float)
    return float(np.sum((x[1:] - x[:-1]) * (v[1:] + v[:-1]) / 2.0))


def normalised_area(curve, perfect):
    """(model area - random area) / (perfect area - random area).
    The random model's curve is the straight line from (0,0) to the curve's end point."""
    x, v = curve
    xp, vp = perfect
    random_area = xp[-1] * vp[-1] / 2.0
    return (_area(x, v) - random_area) / (_area(xp, vp) - random_area)


def qini_coefficient(y, score, t):
    """Normalised area under the Qini curve. 0 = random, 1 = perfect, < 0 = worse than random."""
    return normalised_area(qini_curve(y, score, t), perfect_qini_curve(y, t))


def auuc(y, score, t):
    """Normalised Area Under the Uplift Curve."""
    return normalised_area(uplift_curve(y, score, t), perfect_uplift_curve(y, t))
