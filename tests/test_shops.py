"""Shops: data checks, feature spec, training, decisions and the API."""
import io
import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from uplift.models import SLearner
from uplift.pipeline.registry import Registry
from uplift.pipeline.train_final import decision_rules
from uplift.shops.checks import check, random_test_plan
from uplift.shops.decide import decide, economics
from uplift.shops.simulate import sample_campaign
from uplift.shops.spec import FeatureSpec, suggest_roles
from uplift.shops.train import list_shops, train_shop

MAPPING = {"treatment": "Coupon sent", "outcome": "Bought",
           "features": ["Months as customer", "Orders last year", "Basket value", "Visits last month",
                        "Abandoned cart", "Newsletter opens %", "Region", "Loyalty member"]}


def _xy(df):
    spec = FeatureSpec.infer(df, MAPPING["features"])
    t = (df["Coupon sent"] == "Yes").to_numpy(int)
    y = (df["Bought"] == "Yes").to_numpy(int)
    return spec.encode(df), t, y


@pytest.fixture(scope="module")
def campaign():
    return sample_campaign(8000)


def test_random_campaign_passes(campaign):
    X, t, y = _xy(campaign)
    assert check(X, t, y)["status"] == "ok"


def test_no_control_group_is_blocked(campaign):
    X, t, y = _xy(campaign)
    out = check(X, np.ones_like(t), y)
    assert out["status"] == "blocked" and "No comparison group" in out["items"][0]["title"]


def test_too_little_data_is_blocked(campaign):
    X, t, y = _xy(campaign.head(300))
    assert check(X, t, y)["status"] == "blocked"


def test_non_random_coupons_are_blocked(campaign):
    X, t, y = _xy(campaign)
    picked = (X["orders_last_year"] > X["orders_last_year"].median()).to_numpy(int)  # only frequent buyers
    out = check(X, picked, y)
    assert out["status"] == "blocked"
    assert any(i["title"] == "Coupons don't look random" for i in out["items"])


def test_test_plan_grows_for_smaller_effects():
    assert random_test_plan(0.1, 0.01)["per_group"] > random_test_plan(0.1, 0.02)["per_group"] > 0


def test_spec_handles_missing_and_unseen_values(campaign):
    spec = FeatureSpec.infer(campaign, MAPPING["features"])
    X = spec.encode(pd.DataFrame([{"Region": "Mars", "Orders last year": 3}]))
    assert list(X.columns) == spec.columns()
    region = [c for c in X.columns if c.startswith("region__")]
    assert (X[region] == 0).all(axis=None)                   # unseen category: all zeros
    assert X["basket_value"].isna().all()                    # not given: unknown
    assert X["abandoned_cart"].isna().all()


def test_suggested_roles(campaign):
    roles = suggest_roles(campaign)
    assert roles["treatment"] == "Coupon sent" and roles["outcome"] == "Bought"
    assert "Customer ID" in roles["ignore"]


def test_economics():
    m = economics(uplift=0.10, p1=0.5, order_value=100, margin=0.4, discount=0.1, contact_cost=0.5)
    assert m["extra_profit"] == pytest.approx(4.0) and m["coupon_cost"] == pytest.approx(5.0)
    assert m["expected_gain"] == pytest.approx(-1.5)


def test_train_and_decide(campaign, tmp_path):
    out = train_shop(campaign, MAPPING, {"order_value": 30, "margin": 0.5, "discount": 0.1}, "Test shop",
                     registry=tmp_path)
    assert out["status"] == "trained" and out["trust"]["level"] in {"reliable", "weak"}
    assert list_shops(tmp_path)[0]["id"] == "test_shop"
    model, card = Registry(tmp_path).load(out["ref"])
    r = decide(model, card, {"Abandoned cart": "Yes", "Orders last year": 0})
    assert set(r) >= {"uplift", "send_coupon", "money", "drivers", "notes", "segment"}
    assert decide(model, card, {})["notes"]                  # nothing known: says so


def test_blocked_data_trains_nothing(campaign, tmp_path):
    df = campaign.assign(**{"Coupon sent": "Yes"})
    assert train_shop(df, MAPPING, {}, "Everyone", registry=tmp_path)["status"] == "blocked"
    assert list_shops(tmp_path) == []


@pytest.fixture(scope="module")
def client(tmp_path_factory, campaign):
    # A tiny production model so the API starts, plus one shop.
    rng = np.random.default_rng(0)
    X = pd.DataFrame(rng.normal(size=(2000, 12)), columns=[f"f{i}" for i in range(12)]).astype("float32")
    t, y = rng.integers(0, 2, 2000), rng.integers(0, 2, 2000)
    m = SLearner(seed=0, n_estimators=10, min_child_samples=50).fit(X, t, y)
    reg_dir = tmp_path_factory.mktemp("registry")
    Registry(reg_dir).register("prod", m, {"features": list(X.columns), "decision_rules": decision_rules(m, X, 0.3, 0.2)},
                               promote=True)
    train_shop(campaign, MAPPING, {}, "Corner shop", registry=reg_dir)
    import os
    os.environ["UPLIFT_REGISTRY"] = str(reg_dir)
    os.environ["UPLIFT_PLANS"] = str(reg_dir / "plans")
    os.environ["UPLIFT_PRIVATE"] = str(tmp_path_factory.mktemp("private"))
    from api.main import app
    with TestClient(app) as c:
        token = c.post("/auth/signup", json={"name": "owner1", "password": "correct horse"}).json()["token"]
        c.headers["Authorization"] = f"Bearer {token}"
        yield c
    del os.environ["UPLIFT_REGISTRY"], os.environ["UPLIFT_PLANS"], os.environ["UPLIFT_PRIVATE"]


def test_api_shops(client, campaign):
    shops = client.get("/shops").json()
    assert [s["id"] for s in shops] == ["corner_shop"]
    card = client.get("/shops/corner_shop").json()
    assert card["spec"] and card["profiles"] and card["trust"]["level"]
    r = client.post("/shops/corner_shop/score", json={"values": {"Abandoned cart": "Yes"}, "offer": {"discount": 0.2}})
    assert r.status_code == 200 and isinstance(r.json()["send_coupon"], bool)
    assert client.get("/shops/nope").status_code == 404


def test_api_upload(client, campaign):
    csv = campaign.head(6000).to_csv(index=False).encode()
    info = client.post("/shops/inspect", files={"file": ("c.csv", io.BytesIO(csv), "text/csv")}).json()
    assert info["suggested"]["treatment"] == "Coupon sent"
    cfg = {"name": "Uploaded", "mapping": MAPPING, "settings": {"margin": 0.4}}
    r = client.post("/shops", files={"file": ("c.csv", io.BytesIO(csv), "text/csv")}, data={"config": json.dumps(cfg)})
    assert r.status_code == 200 and r.json()["status"] == "trained"
    bad = {**cfg, "mapping": {**MAPPING, "features": ["Bought"]}}
    r = client.post("/shops", files={"file": ("c.csv", io.BytesIO(csv), "text/csv")}, data={"config": json.dumps(bad)})
    assert r.status_code == 400


def test_plan_sends_only_when_it_pays(campaign, tmp_path):
    from uplift.shops.plan import plan
    out = train_shop(campaign, MAPPING, {"order_value": 40, "margin": 0.5, "discount": 0.1}, "Planner", registry=tmp_path)
    model, card = Registry(tmp_path).load(out["ref"])
    customers = campaign.drop(columns=["Coupon sent", "Bought"]).head(1000)
    r = plan(model, card, customers, budget=100)
    assert r["plan"]["customers"] <= 100 and r["n"] == 1000 and not r["missing_columns"]
    sent = [row for row in r["rows"] if row["decision"] == "Send discount"]
    assert all(row["expected_gain"] > 0 for row in sent)
    assert r["rows"][0]["customer"].startswith("C")           # the ID column is kept
    assert r["plan"]["expected_profit"] >= r["most_likely_buyers"]["expected_profit"]
    # A list missing a detail still plans, and says so.
    r2 = plan(model, card, customers.drop(columns=["Abandoned cart"]), budget=100)
    assert r2["missing_columns"] == ["Abandoned cart"]
    # A huge discount: nobody is worth it.
    r3 = plan(model, card, customers, offer={"discount": 0.9})
    assert r3["plan"]["customers"] == 0


def test_api_plan(client, campaign):
    csv = campaign.drop(columns=["Coupon sent", "Bought"]).head(500).to_csv(index=False).encode()
    r = client.post("/shops/corner_shop/plan", files={"file": ("list.csv", io.BytesIO(csv), "text/csv")},
                    data={"config": json.dumps({"budget": 50})})
    assert r.status_code == 200 and len(r.json()["rows"]) == 500
    assert client.get("/shops/corner_shop/plan").json()["n"] == 500
    assert client.get("/shops/corner_shop/sample-list").status_code == 200
    bad = io.BytesIO(b"x,y\n1,2\n")
    assert client.post("/shops/corner_shop/plan", files={"file": ("b.csv", bad, "text/csv")}).status_code == 400


def test_plan_reports_messy_lists(campaign, tmp_path):
    from uplift.shops.plan import plan
    out = train_shop(campaign, MAPPING, {}, "Messy", registry=tmp_path)
    model, card = Registry(tmp_path).load(out["ref"])
    customers = campaign.drop(columns=["Coupon sent", "Bought"]).head(300).copy()
    customers = pd.concat([customers, customers.head(5)])             # repeated customers
    customers["Orders last year"] = customers["Orders last year"].astype(object)
    customers.iloc[0, customers.columns.get_loc("Orders last year")] = "lots"   # not a number
    r = plan(model, card, customers)
    assert r["n"] == 300
    text = " ".join(r["warnings"])
    assert "repeated customer ID" in text and "aren't numbers" in text


def test_api_reads_real_exports(client, campaign):
    body = campaign.drop(columns=["Coupon sent", "Bought"]).head(100)
    semicolon = ("\ufeff" + body.to_csv(index=False, sep=";")).encode("utf-8")
    r = client.post("/shops/corner_shop/plan", files={"file": ("list.csv", io.BytesIO(semicolon), "text/csv")})
    assert r.status_code == 200 and r.json()["n"] == 100
    xlsx = io.BytesIO()
    body.to_excel(xlsx, index=False)
    r = client.post("/shops/corner_shop/plan", files={"file": ("list.xlsx", io.BytesIO(xlsx.getvalue()), "application/octet-stream")})
    assert r.status_code == 200 and r.json()["n"] == 100
    header_only = (",".join(body.columns) + "\n").encode()
    assert client.post("/shops/corner_shop/plan", files={"file": ("h.csv", io.BytesIO(header_only), "text/csv")}).status_code == 400
    for cfg in ({"budget": -1}, {"offer": {"discount": 1.5}}, {"offer": {"margin": -0.2}}):
        r = client.post("/shops/corner_shop/plan", files={"file": ("l.csv", io.BytesIO(semicolon), "text/csv")},
                        data={"config": json.dumps(cfg)})
        assert r.status_code == 400, cfg


def test_owners_only_see_their_own_shops(client, campaign):
    csv = campaign.head(6000).to_csv(index=False).encode()
    cfg = {"name": "Private shop", "mapping": MAPPING, "settings": {}}
    r = client.post("/shops", files={"file": ("c.csv", io.BytesIO(csv), "text/csv")}, data={"config": json.dumps(cfg)})
    sid = r.json()["id"]
    assert sid in [s["id"] for s in client.get("/shops").json()]
    # Signed out: nothing about shops.
    anon = {"Authorization": ""}
    assert client.get("/shops", headers=anon).status_code == 401
    assert client.get(f"/shops/{sid}/sample-list", headers=anon).status_code == 401
    # Another owner: sees the built-in shop but not this one, and can't touch it.
    other = client.post("/auth/signup", json={"name": "owner2", "password": "another pass"}).json()["token"]
    h = {"Authorization": f"Bearer {other}"}
    ids = [s["id"] for s in client.get("/shops", headers=h).json()]
    assert "corner_shop" in ids and sid not in ids
    for method, path in [("get", f"/shops/{sid}"), ("get", f"/shops/{sid}/sample-list"), ("get", f"/shops/{sid}/plans"),
                         ("post", f"/shops/{sid}/score"), ("delete", f"/shops/{sid}"), ("patch", f"/shops/{sid}/settings")]:
        kw = {"json": {}} if method in ("post", "patch") else {}
        assert getattr(client, method)(path, headers=h, **kw).status_code == 404, path
    # Wrong password, short password, taken name.
    assert client.post("/auth/login", json={"name": "owner2", "password": "nope nope"}).status_code == 401
    assert client.post("/auth/signup", json={"name": "owner3", "password": "short"}).status_code == 400
    assert client.post("/auth/signup", json={"name": "owner2", "password": "another pass"}).status_code == 400
    # The owner can change settings (checked) and delete; built-in shops can't be changed.
    assert client.patch(f"/shops/{sid}/settings", json={"margin": 0.45, "currency": "₹"}).json()["margin"] == 0.45
    assert client.get(f"/shops/{sid}").json()["settings"]["currency"] == "₹"
    assert client.patch(f"/shops/{sid}/settings", json={"discount": 2}).status_code == 400
    assert client.patch("/shops/corner_shop/settings", json={"margin": 0.4}).status_code == 403
    assert client.delete("/shops/corner_shop").status_code == 403
    assert client.delete(f"/shops/{sid}").status_code == 200
    assert sid not in [s["id"] for s in client.get("/shops").json()]


def test_holdout_and_measured_results(client, campaign):
    customers = campaign.drop(columns=["Coupon sent", "Bought"]).head(3000)
    csv = customers.to_csv(index=False).encode()
    r = client.post("/shops/corner_shop/plan", files={"file": ("l.csv", io.BytesIO(csv), "text/csv")},
                    data={"config": json.dumps({"holdout": 0.2})}).json()
    rows = pd.DataFrame(r["rows"])
    sent, held = (rows["decision"] == "Send discount").sum(), (rows["decision"] == "Hold back (comparison)").sum()
    assert held == r["held_back"] > 0 and abs(held - round(0.2 * (sent + held))) <= 1
    # Simulate the campaign: discounted customers buy more.
    rng = np.random.default_rng(1)
    p = np.where(rows["decision"] == "Send discount", 0.30, 0.10)
    after = pd.DataFrame({"Customer ID": rows["customer"], "Purchased": np.where(rng.random(len(rows)) < p, "yes", "no")})
    res = client.post(f"/shops/corner_shop/plans/{r['plan_id']}/results",
                      files={"file": ("after.csv", io.BytesIO(after.to_csv(index=False).encode()), "text/csv")}).json()
    assert res["outcome_column"] == "Purchased" and res["matched"] == len(rows)
    lo, hi = res["uplift_ci"]
    assert lo < 0.20 < hi and lo > 0                     # true effect 0.20 is inside the interval
    plans = client.get("/shops/corner_shop/plans").json()
    assert plans[0]["plan_id"] == r["plan_id"] and plans[0]["results"]["matched"] == len(rows)
    assert client.get(f"/shops/corner_shop/plans/{r['plan_id']}/list").status_code == 200
    assert client.get("/shops/corner_shop/plans/../../x/list").status_code == 404


def test_column_matching(client, campaign):
    customers = campaign.drop(columns=["Coupon sent", "Bought"]).head(200)
    renamed = customers.rename(columns={"Orders last year": "orders_last_yr", "Basket value": "basket_val"})
    csv = renamed.to_csv(index=False).encode()
    r = client.post("/shops/corner_shop/plan", files={"file": ("l.csv", io.BytesIO(csv), "text/csv")}).json()
    assert r["suggested_matches"] == {"Orders last year": "orders_last_yr", "Basket value": "basket_val"}
    cols = {"columns": r["suggested_matches"]}
    r2 = client.post("/shops/corner_shop/plan", files={"file": ("l.csv", io.BytesIO(csv), "text/csv")},
                     data={"config": json.dumps(cols)}).json()
    assert "Orders last year" not in r2["missing_columns"]
    # Nothing matches: the error lists both sides so the page can offer matching.
    odd = customers.copy()
    odd.columns = [f"col{i}" for i in range(len(odd.columns))]
    r3 = client.post("/shops/corner_shop/plan", files={"file": ("o.csv", io.BytesIO(odd.to_csv(index=False).encode()), "text/csv")})
    assert r3.status_code == 400 and "model_columns" in r3.json()["detail"]


def test_cloud_copy_survives_a_wiped_server(tmp_path, monkeypatch):
    """With Supabase configured, files written under the private folder are uploaded and
    come back after the folder is wiped (as on a free host's restart)."""
    from uplift.shops import cloud
    store: dict[str, bytes] = {}

    def fake(method, path, body=None, content_type="", extra=None):
        bucket_prefix = "object/uplift-private/"
        if method == "POST" and path == "bucket":
            return b"{}"
        if method == "POST" and path.startswith("object/list/"):
            prefix = json.loads(body)["prefix"]
            names = {}
            for k in store:
                if prefix and not k.startswith(prefix + "/"):
                    continue
                rest = k[len(prefix) + 1:] if prefix else k
                head, _, tail = rest.partition("/")
                names[head] = None if tail else "file"
            return json.dumps([{"name": n, "id": i} for n, i in names.items()]).encode()
        if method == "POST" and path.startswith(bucket_prefix):
            store[path[len(bucket_prefix):]] = body
            return b"{}"
        if method == "GET":
            return store[path[len(bucket_prefix):]]
        if method == "DELETE":
            for k in json.loads(body)["prefixes"]:
                store.pop(k, None)
            return b"{}"
        raise AssertionError(path)

    monkeypatch.setenv("SUPABASE_URL", "https://example.invalid")
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "test-key")
    monkeypatch.setattr(cloud, "_request", fake)
    root = tmp_path / "private"
    # If the start-up restore fails (Supabase paused), nothing is uploaded over the good copy.
    store["accounts.json"] = b"good copy"
    real = fake
    monkeypatch.setattr(cloud, "_request", lambda *a, **k: (_ for _ in ()).throw(OSError("paused")))
    monkeypatch.setattr(cloud, "_restored", False)
    assert cloud.pull(root) == 0
    monkeypatch.setattr(cloud, "_request", real)
    root.mkdir(parents=True, exist_ok=True)
    (root / "accounts.json").write_text("{}")
    cloud.push(root, root / "accounts.json")
    assert store == {"accounts.json": b"good copy"}
    assert cloud.pull(root) == 1 and (root / "accounts.json").read_bytes() == b"good copy"
    store.clear()
    (root / "plans" / "ann" / "shop1").mkdir(parents=True)
    (root / "accounts.json").write_text('{"users": {}}')
    (root / "plans" / "ann" / "shop1" / "p1.json").write_text("{}")
    cloud.push(root, root / "accounts.json", root / "plans")
    assert set(store) == {"accounts.json", "plans/ann/shop1/p1.json"}
    import shutil
    shutil.rmtree(root)
    assert cloud.pull(root) == 2 and (root / "plans" / "ann" / "shop1" / "p1.json").exists()
    cloud.remove(root, root / "plans" / "ann" / "shop1")
    assert set(store) == {"accounts.json"}


def test_login_lockout_and_invite_code(client, monkeypatch):
    for _ in range(5):
        assert client.post("/auth/login", json={"name": "lockme", "password": "wrong pass"}).status_code == 401
    assert client.post("/auth/login", json={"name": "lockme", "password": "wrong pass"}).status_code == 429
    monkeypatch.setenv("UPLIFT_SIGNUP_CODE", "letmein")
    assert client.get("/site").json()["invite_required"] is True
    assert client.post("/auth/signup", json={"name": "invited", "password": "long enough"}).status_code == 403
    assert client.post("/auth/signup", json={"name": "invited", "password": "long enough", "invite": "letmein"}).status_code == 200
