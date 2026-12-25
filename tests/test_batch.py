import numpy as np
import pandas as pd

from batch import score_all
from uplift.data.datasets import make_synthetic
from uplift.models import XLearner
from uplift.pipeline.registry import Registry
from uplift.pipeline.train_final import decision_rules
from uplift.serving import score_frame

FEATS = [f"f{i}" for i in range(12)]


def test_chunks_cover_all_rows_match_offline_and_resume(tmp_path):
    d = make_synthetic(n=5_000, n_features=12, seed=4)
    d.X.columns = FEATS
    m = XLearner(seed=0, n_estimators=30, num_leaves=7, min_child_samples=100).fit(d.X, d.t, d.y)
    rules = decision_rules(m, d.X, 0.1, 0.2)
    Registry(tmp_path / "reg").register("tiny", m, {"features": FEATS, "decision_rules": rules},
                                        promote=True)
    feats = tmp_path / "X.npy"
    np.save(feats, d.X.to_numpy(np.float32))
    tasks = score_all.plan(len(d.X), 1_234, tmp_path / "out")
    (tmp_path / "out").mkdir()
    assert tasks[-1]["stop"] == len(d.X) and len(tasks) == 5
    score_all._init_worker(str(tmp_path / "reg"), str(feats))
    first = [score_all._score_chunk(t) for t in tasks]
    again = [score_all._score_chunk(t) for t in tasks]
    assert not any(r["skipped"] for r in first) and all(r["skipped"] for r in again)
    out = pd.concat(pd.read_parquet(t["out"]) for t in tasks)
    assert out.row_id.tolist() == list(range(len(d.X)))
    off = score_frame(m, rules, d.X.astype("float32"))
    np.testing.assert_allclose(out.uplift.to_numpy(), off.uplift.to_numpy(), atol=1e-6)
    assert (out.segment.to_numpy() == off.segment.to_numpy()).all()
    # holdout customers never get a coupon; everyone else follows the model
    assert not out[out.holdout].send_coupon.any()
    np.testing.assert_array_equal(out[~out.holdout].send_coupon.to_numpy(),
                                  off.send_coupon.to_numpy()[~out.holdout.to_numpy()])


def test_holdout_is_stable_and_about_the_right_size():
    ids = np.arange(1_000_000)
    h = score_all.in_holdout(ids, 0.05)
    assert abs(h.mean() - 0.05) < 0.002
    assert (score_all.in_holdout(ids[::7], 0.05) == h[::7]).all()
