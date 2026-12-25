"""Correctness on synthetic data, where the true uplift of every row is known."""
import numpy as np
import pytest

from uplift.data.datasets import make_synthetic
from uplift.data.split import stratified_split
from uplift.metrics.curves import qini_coefficient
from uplift.metrics.ranking import pehe
from uplift.models import (ClassTransformation, RandomTargeting, ResponseModel, SLearner,
                           TLearner, XLearner)

# Strongly regularised trees: with tiny effects (~3 points) and a 15% control group,
# flexible trees fit noise and the T-/X-learner difference of two noisy models explodes.
SMALL = dict(n_estimators=100, learning_rate=0.03, num_leaves=8, min_child_samples=500)


@pytest.fixture(scope="module")
def split():
    return stratified_split(make_synthetic(n=60_000, seed=1), seed=1)


@pytest.mark.parametrize("cls", [SLearner, TLearner, XLearner, ClassTransformation])
def test_uplift_models_recover_true_effect(split, cls):
    tr, te = split
    m = cls(seed=0, **SMALL).fit(tr.X, tr.t, tr.y)
    pred = m.predict_uplift(te.X)
    # 1) beats the trivial "everyone has zero uplift" estimate
    assert pehe(te.tau, pred) < pehe(te.tau, np.zeros_like(pred))
    # 2) ranks people in the same direction as the truth
    assert np.corrcoef(pred, te.tau)[0, 1] > 0.3


def test_uplift_beats_response_on_true_ranking(split):
    """The synthetic design separates 'who buys' (x0, x1) from 'who is persuaded' (x2, x3).
    Measured with the TRUE effect, uplift ranking must beat buy-likelihood ranking."""
    tr, te = split
    resp = ResponseModel(seed=0, **SMALL).fit(tr.X, tr.t, tr.y).predict_uplift(te.X)
    xl = XLearner(seed=0, **SMALL).fit(tr.X, tr.t, tr.y).predict_uplift(te.X)
    top = lambda s: te.tau[np.argsort(-s)[: len(s) // 5]].mean()  # true uplift in top 20%
    assert top(xl) > top(resp)


def test_random_is_near_zero_qini(split):
    _, te = split
    s = RandomTargeting(seed=0).predict_uplift(te.X)
    assert abs(qini_coefficient(te.y, s, te.t)) < 0.1


def test_split_keeps_cell_shares(split):
    tr, te = split
    for a, b in [(1, 1), (0, 1), (0, 0)]:
        share = lambda d: np.mean((d.t == a) & (d.y == b))
        assert share(tr) == pytest.approx(share(te), abs=2e-3)
