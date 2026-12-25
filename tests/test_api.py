"""API tests against a tiny registry built from synthetic data (fast, no Criteo needed)."""
import numpy as np
import pytest
from fastapi.testclient import TestClient

from uplift.data.datasets import make_synthetic
from uplift.models import XLearner
from uplift.pipeline.registry import Registry
from uplift.pipeline.train_final import decision_rules
from uplift.serving import score_frame

FEATS = [f"f{i}" for i in range(12)]


@pytest.fixture(scope="module")
def client(tmp_path_factory, monkeypatch_module):
    d = make_synthetic(n=20_000, n_features=12, seed=3)
    d.X.columns = FEATS
    m = XLearner(seed=0, n_estimators=50, num_leaves=7, min_child_samples=200).fit(d.X, d.t, d.y)
    rules = decision_rules(m, d.X.iloc[:5000], 0.1, 0.2)
    reg_dir = tmp_path_factory.mktemp("registry")
    Registry(reg_dir).register("tiny", m, {"features": FEATS, "decision_rules": rules,
                                           "metrics": {"headline": "test"}}, promote=True)
    monkeypatch_module.setenv("UPLIFT_REGISTRY", str(reg_dir))
    from api.main import app
    with TestClient(app) as c:
        c.data = d
        c.model, c.rules = m, rules
        yield c


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


def row(c, i):
    return {k: float(v) for k, v in c.data.X.iloc[i].items()}


def test_health_and_card(client):
    assert client.get("/health").json()["model"] == "tiny/v1"
    assert client.get("/model").json()["features"] == FEATS


def test_single_score_matches_offline_scoring(client):
    r = client.post("/score", json=row(client, 7)).json()
    off = score_frame(client.model, client.rules, client.data.X.iloc[[7]].astype("float32")).iloc[0]
    assert r["uplift"] == pytest.approx(off.uplift, abs=1e-6)
    assert r["segment"] == off.segment
    assert r["send_coupon"] == (r["segment"] == "persuadable")
    assert r["uplift"] == pytest.approx(r["p_with_coupon"] - r["p_without_coupon"], abs=0.2)


def test_batch_and_share_targeted(client):
    rows = [row(client, i) for i in range(2000)]
    out = client.post("/score/batch", json={"customers": rows}).json()
    assert len(out) == 2000
    share = np.mean([o["send_coupon"] for o in out])
    assert 0.03 < share < 0.2  # thresholds were set to target about 10%


def test_validation_errors(client):
    bad = row(client, 0); bad.pop("f3")
    assert client.post("/score", json=bad).status_code == 422
    assert client.post("/score/batch", json={"customers": []}).status_code == 422
    assert client.post("/score", json={**row(client, 0), "f1": "abc"}).status_code == 422


def test_registry_versions_are_immutable(tmp_path):
    reg = Registry(tmp_path)
    a = reg.register("m", {"x": 1}, {"metrics": {}})
    b = reg.register("m", {"x": 2}, {"metrics": {}}, promote=True)
    assert (a, b) == ("m/v1", "m/v2") and reg.production_ref() == "m/v2"
    reg.promote("m/v1")
    assert reg.load()[0] == {"x": 1}
    with pytest.raises(KeyError):
        reg.promote("m/v9")
