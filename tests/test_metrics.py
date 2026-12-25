"""Our metrics must match scikit-uplift exactly on the same predictions (milestone 1),
and behave sensibly on known cases."""
import numpy as np
import pytest
from sklift import metrics as sk

from uplift.metrics.curves import auuc, qini_coefficient, qini_curve, uplift_curve
from uplift.metrics.ranking import decile_table, pehe, uplift_at_k


def fake_trial(n=5000, seed=0, ties=False):
    rng = np.random.default_rng(seed)
    t = (rng.random(n) < 0.7).astype(int)
    score = rng.normal(size=n)
    if ties:
        score = np.round(score, 1)  # many equal scores
    p = 0.1 + 0.05 * t * (score > 0)  # treatment helps only when score > 0
    y = (rng.random(n) < p).astype(int)
    return y, score, t


@pytest.mark.parametrize("seed", [0, 1, 2])
@pytest.mark.parametrize("ties", [False, True])
def test_curves_match_sklift(seed, ties):
    y, s, t = fake_trial(seed=seed, ties=ties)
    for ours, theirs in [(qini_curve, sk.qini_curve), (uplift_curve, sk.uplift_curve)]:
        x1, v1 = ours(y, s, t)
        x2, v2 = theirs(y, s, t)
        np.testing.assert_allclose(x1, x2)
        np.testing.assert_allclose(v1, v2, atol=1e-9)


@pytest.mark.parametrize("seed", [0, 1, 2])
@pytest.mark.parametrize("ties", [False, True])
def test_scores_match_sklift(seed, ties):
    y, s, t = fake_trial(seed=seed, ties=ties)
    assert qini_coefficient(y, s, t) == pytest.approx(sk.qini_auc_score(y, s, t), abs=1e-10)
    assert auuc(y, s, t) == pytest.approx(sk.uplift_auc_score(y, s, t), abs=1e-10)
    for k in (0.1, 0.2, 0.3):
        assert uplift_at_k(y, s, t, k) == pytest.approx(
            sk.uplift_at_k(y, s, t, strategy="overall", k=k), abs=1e-12)


def test_good_ranking_beats_random_and_reverse_is_negative():
    y, s, t = fake_trial(n=40000, seed=3)
    rand = np.random.default_rng(0).random(len(y))
    assert qini_coefficient(y, s, t) > 0.05
    assert abs(qini_coefficient(y, rand, t)) < 0.05
    assert qini_coefficient(y, -s, t) < 0


def test_perfect_ordering_scores_one():
    y, _, t = fake_trial(seed=4)
    ideal = y * t - y * (1 - t)
    assert qini_coefficient(y, ideal, t) == pytest.approx(1.0)


def test_decile_table_shape_and_counts():
    y, s, t = fake_trial(seed=5)
    d = decile_table(y, s, t)
    assert len(d) == 10 and d.n.sum() == len(y)
    assert d.predicted_uplift.is_monotonic_decreasing


def test_pehe():
    assert pehe([0.1, 0.2], [0.1, 0.2]) == 0
    assert pehe([0, 0], [0.3, -0.3]) == pytest.approx(0.3)


def test_poisson_bootstrap_point_estimates_are_exact_and_cis_cover():
    from uplift.metrics.bootstrap import bootstrap_metrics
    y, s, t = fake_trial(n=20000, seed=6, ties=True)
    r = bootstrap_metrics(y, s, t, n_boot=50)
    assert r["qini"]["estimate"] == pytest.approx(qini_coefficient(y, s, t), abs=1e-12)
    assert r["auuc"]["estimate"] == pytest.approx(auuc(y, s, t), abs=1e-12)
    for name, m in r.items():
        assert m["ci_low"] <= m["estimate"] <= m["ci_high"], name
