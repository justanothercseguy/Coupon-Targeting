"""/score/readable: plain-language customer -> Hillstrom-model decision."""
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from uplift.models import SLearner
from uplift.pipeline.registry import Registry
from uplift.pipeline.train_final import decision_rules
from uplift.readable import SPEND_COLUMNS, hillstrom_features
from uplift.serving import score_frame

COLS = ["recency", "history", "mens", "womens", "newbie", *SPEND_COLUMNS,
        "zip_code_rural", "zip_code_surburban", "zip_code_urban",
        "channel_multichannel", "channel_phone", "channel_web"]
CUSTOMER = dict(recency=2, history=420.5, mens=False, womens=True, newbie=False,
                zip_code="suburban", channel="web")


def _fake_hillstrom(n=6000, seed=0):
    """Random customers in Hillstrom's columns, with an effect for recent buyers."""
    rng = np.random.default_rng(seed)
    rows = [hillstrom_features(int(rng.integers(1, 13)), float(rng.uniform(30, 2000)),
                               bool(rng.integers(2)), bool(rng.integers(2)), bool(rng.integers(2)),
                               str(rng.choice(["urban", "suburban", "rural"])),
                               str(rng.choice(["web", "phone", "multichannel"]))) for _ in range(n)]
    X = pd.DataFrame(rows, columns=COLS).astype("float32")
    t = rng.integers(0, 2, n)
    p = 0.1 + 0.1 * t * (X["recency"].to_numpy() < 4)
    return X, t, (rng.random(n) < p).astype(int)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    X, t, y = _fake_hillstrom()
    m = SLearner(seed=0, n_estimators=30, num_leaves=7, min_child_samples=100).fit(X, t, y)
    rules = decision_rules(m, X.iloc[:2000], 0.3, 0.2)
    reg_dir = tmp_path_factory.mktemp("registry")
    reg = Registry(reg_dir)
    reg.register("prod", m, {"features": COLS, "decision_rules": rules}, promote=True)
    reg.register("s_learner_hillstrom_visit", m, {"features": COLS, "decision_rules": rules})
    mp = pytest.MonkeyPatch()
    mp.setenv("UPLIFT_REGISTRY", str(reg_dir))
    from api.main import app
    with TestClient(app) as c:
        c.model, c.rules = m, rules
        yield c
    mp.undo()


def test_readable_matches_direct_scoring(client):
    r = client.post("/score/readable", json=CUSTOMER)
    assert r.status_code == 200
    body = r.json()
    X = pd.DataFrame([hillstrom_features(**CUSTOMER)], columns=COLS).astype("float32")
    want = score_frame(client.model, client.rules, X).iloc[0]
    assert body["model"] == "s_learner_hillstrom_visit/v1"
    assert body["uplift"] == pytest.approx(want["uplift"])
    assert body["segment"] == want["segment"]


@pytest.mark.parametrize("bad", [{"zip_code": "mars"}, {"recency": 0}, {"history": -5}])
def test_readable_rejects_bad_input(client, bad):
    assert client.post("/score/readable", json={**CUSTOMER, **bad}).status_code == 422
