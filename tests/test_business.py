import numpy as np
import pytest

from uplift.business.profit import Assumptions, best_under_budget, profit_curve, with_holdout
from uplift.metrics.bootstrap import paired_bootstrap
from uplift.metrics.curves import qini_coefficient


def trial(n=40000, seed=0):
    rng = np.random.default_rng(seed)
    t = (rng.random(n) < 0.8).astype(int)
    x = rng.normal(size=n)
    p = 0.05 + 0.04 * t * (x > 0)  # coupon works only for x > 0
    return (rng.random(n) < p).astype(int), t, x


def test_profit_curve_matches_hand_formula_at_full_targeting():
    y, t, x = trial()
    a = Assumptions(10, 1, 0.1, scale_to=len(y))
    c = profit_curve(y, t, x, a, shares=[1.0])
    r_t, r_c = y[t == 1].mean(), y[t == 0].mean()
    n = len(y)
    assert c["profit"][0] == pytest.approx(10 * n * (r_t - r_c) - 1 * n * r_t - 0.1 * n)
    assert c["wasted_share"][0] == pytest.approx(r_c / r_t)


def test_good_ranking_has_less_waste_and_more_profit_at_same_budget():  # grid: 0.1% steps
    y, t, x = trial()
    a = Assumptions(10, 1, 0.1)
    good, bad = profit_curve(y, t, x, a), profit_curve(y, t, -x, a)
    budget = good["spend"][499]  # what targeting 50% by the good model costs
    g, b = best_under_budget(good, budget), best_under_budget(bad, budget)
    assert g["profit"] > b["profit"]
    assert good["wasted_share"][299] < bad["wasted_share"][299]


def test_unprofitable_means_target_nobody():
    y, t, x = trial()
    c = profit_curve(y, t, x, Assumptions(0.0, 1, 1))
    assert best_under_budget(c, 1e12)["share"] == 0.0


def test_holdout_scales_profit():
    choice = {"share": .3, "targeted": 100.0, "extra_outcomes": 10.0, "spend": 50.0,
              "profit": 20.0, "wasted_share": .4}
    h = with_holdout(choice, 0.05)
    assert h["profit"] == pytest.approx(19.0) and h["profit_given_up_for_measurement"] == 1.0


def test_paired_bootstrap_point_values_and_sign():
    y, t, x = trial()
    r = paired_bootstrap(y, t, x, np.random.default_rng(1).random(len(y)), n_boot=50)
    assert r["qini"]["a"] == pytest.approx(qini_coefficient(y, x, t), abs=1e-12)
    assert r["qini"]["diff_ci_low"] > 0  # the real signal clearly beats random scores
