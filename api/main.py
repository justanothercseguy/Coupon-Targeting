"""FastAPI scoring service.

    GET  /health          liveness + which model version is loaded
    GET  /model           the model card (metrics, decision rules, data info)
    POST /score           one customer  -> uplift, segment, decision
    POST /score/batch     up to 10,000 customers in one call
    POST /score/readable  one NEW customer described in plain terms (months since last
                          purchase, spend, ...), scored by the Hillstrom model
    GET  /shops                 every shop with its own model (built-in and added)
    GET  /shops/{id}            one shop: form fields, settings, checks, trust, metrics
    POST /shops/{id}/score      one customer for that shop -> decision, money, reasons
    POST /shops/inspect         a past-campaign CSV -> its columns + suggested roles
    POST /shops                 CSV + settings -> checks, then trains that shop's model
    POST /shops/{id}/plan       the shop's current customer list (CSV) + budget -> who to
                                send a discount to, who to skip and why, cost and profit
    GET  /shops/{id}/plan       the shop's latest plan (summary + top customers)
    GET  /shops/{id}/sample-list   example customer list to try planning with
    PATCH  /shops/{id}/settings  change a shop's money settings (no retraining)
    DELETE /shops/{id}           delete one of your shops and its plans
    GET  /shops/{id}/plans       your plans for the shop, with measured results if any
    GET  /shops/{id}/plans/{p}/list      the full plan as CSV
    POST /shops/{id}/plans/{p}/results   who bought after the campaign -> measured effect
    POST /auth/signup, /auth/login, /auth/logout; GET /auth/me
                                Every /shops call needs a signed-in owner; each owner only
                                sees their own shops plus the built-in examples.

The production model is loaded ONCE at startup (lifespan), not per request: loading
takes far longer than scoring. Set UPLIFT_REGISTRY to point at another registry folder.
Run: uvicorn api.main:app --port 8000
"""
from __future__ import annotations

import os
import time
from contextlib import asynccontextmanager
from typing import Literal

import io
import json
import secrets
import shutil
import threading
from pathlib import Path

import pandas as pd
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from uplift.pipeline.registry import DEFAULT_DIR, Registry
from uplift.readable import hillstrom_features
from uplift.serving import score_frame
from uplift.shops.decide import decide
from uplift.shops import cloud
from uplift.shops.accounts import Accounts, AuthError
from uplift.shops.plan import plan, save_latest, suggest_matches
from uplift.shops.results import guess_columns, measure
from uplift.shops.spec import suggest_roles
from uplift.shops.train import delete_shop, list_shops, train_shop

STATE: dict = {}
MAX_BATCH = 10_000


@asynccontextmanager
async def lifespan(app: FastAPI):
    reg = Registry(os.environ.get("UPLIFT_REGISTRY", DEFAULT_DIR))
    t0 = time.perf_counter()
    STATE["registry"] = reg
    STATE["shops"] = {}  # shop id -> (model, card), loaded on first use
    # On a host that wipes files on restart, bring back accounts, shops and plans from
    # the cloud copy (only when Supabase is configured; see uplift/shops/cloud.py).
    await run_in_threadpool(cloud.pull, _private_root())
    STATE["model"], STATE["card"] = reg.load()
    STATE["load_seconds"] = time.perf_counter() - t0
    # Second model for the readable form. Optional: if it isn't registered the rest
    # of the API still works and /score/readable answers 503.
    ref = os.environ.get("UPLIFT_READABLE_MODEL", "s_learner_hillstrom_visit/v1")
    try:
        STATE["readable_model"], STATE["readable_card"] = reg.load(ref)
    except FileNotFoundError:
        pass
    yield
    STATE.clear()


app = FastAPI(title="Coupon uplift scoring", lifespan=lifespan)
# The website calls the API from the browser, so the site's origin must be allowed.
# Comma-separated list in UPLIFT_CORS_ORIGINS; default = the local dev/preview servers.
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("UPLIFT_CORS_ORIGINS",
                                 "http://localhost:5173,http://localhost:4173").split(","),
    allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["*"])


class Customer(BaseModel):
    # Criteo's 12 anonymised features. Field names = training column names.
    f0: float; f1: float; f2: float; f3: float; f4: float; f5: float
    f6: float; f7: float; f8: float; f9: float; f10: float; f11: float


class Batch(BaseModel):
    customers: list[Customer] = Field(..., min_length=1)


class Score(BaseModel):
    uplift: float
    p_without_coupon: float
    p_with_coupon: float
    segment: str
    send_coupon: bool


def _score(rows: list[Customer]) -> list[dict]:
    card = STATE["card"]
    X = pd.DataFrame([r.model_dump() for r in rows], columns=card["features"]).astype("float32")
    return score_frame(STATE["model"], card["decision_rules"], X).to_dict("records")


@app.get("/health")
def health():
    return {"status": "ok", "model": STATE["card"]["ref"],
            "load_seconds": round(STATE["load_seconds"], 3)}


@app.get("/model")
def model_card():
    return STATE["card"]


@app.post("/score", response_model=Score)
def score_one(c: Customer):
    return _score([c])[0]


@app.post("/score/batch", response_model=list[Score])
def score_batch(b: Batch):
    if len(b.customers) > MAX_BATCH:
        raise HTTPException(413, f"at most {MAX_BATCH} customers per call")
    return _score(b.customers)


class ReadableCustomer(BaseModel):
    """A new customer in plain terms (the Hillstrom email experiment's fields)."""
    recency: int = Field(..., ge=1, le=12, description="months since last purchase")
    history: float = Field(..., ge=0, le=10_000, description="dollars spent in the past year")
    mens: bool = Field(..., description="bought men's merchandise in the past year")
    womens: bool = Field(..., description="bought women's merchandise in the past year")
    newbie: bool = Field(..., description="new customer in the past 12 months")
    zip_code: Literal["urban", "suburban", "rural"]
    channel: Literal["web", "phone", "multichannel"]


class ReadableScore(Score):
    model: str


@app.post("/score/readable", response_model=ReadableScore)
def score_readable(c: ReadableCustomer):
    if "readable_model" not in STATE:
        raise HTTPException(503, "readable-details model is not registered")
    card = STATE["readable_card"]
    row = hillstrom_features(**c.model_dump())
    X = pd.DataFrame([row], columns=card["features"]).astype("float32")
    out = score_frame(STATE["readable_model"], card["decision_rules"], X).to_dict("records")[0]
    return {**out, "model": card["ref"]}


@app.get("/model/readable")
def readable_card():
    if "readable_card" not in STATE:
        raise HTTPException(503, "readable-details model is not registered")
    return STATE["readable_card"]


# ---------- shops: one model per shop, one owner per shop ---------------------------
#
# Two kinds of shop:
#   built-in examples (models/registry, committed): everyone signed in can use them,
#     nobody can change or delete them;
#   shops added through the site (models/private/shops, git-ignored): only their owner
#     can see, plan, score, edit or delete them. Anyone else gets "no shop called ...",
#     the same answer as for a shop that doesn't exist, so shop names don't leak.
# Every /shops request needs a signed-in owner (Authorization: Bearer <token>).

CARD_FIELDS = ["shop", "simulated", "spec", "settings", "profiles", "checks", "trust", "metrics", "data",
               "decision_rules", "important_fields", "note", "ref", "created_at", "offer_columns"]
EDITABLE = {"order_value", "margin", "discount", "contact_cost"}

# Limits a host can tighten through environment variables (a free 512 MB server needs
# smaller files and one heavy job at a time; see render.yaml). Defaults suit a laptop.
def _limit(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


MAX_UPLOAD_BYTES = _limit("UPLIFT_MAX_UPLOAD_MB", 50) * 1024 * 1024
MAX_PLAN_ROWS = _limit("UPLIFT_MAX_PLAN_ROWS", 200_000)
MAX_TRAIN_ROWS = _limit("UPLIFT_MAX_TRAIN_ROWS", 500_000)
MAX_SHOPS = _limit("UPLIFT_MAX_SHOPS_PER_OWNER", 0)          # 0 = no limit
HEAVY = threading.BoundedSemaphore(_limit("UPLIFT_HEAVY_JOBS", 2))  # training/planning at once


def _heavy(fn, *args, **kwargs):
    with HEAVY:
        return fn(*args, **kwargs)


def _private_root() -> Path:
    return Path(os.environ.get("UPLIFT_PRIVATE", Path(DEFAULT_DIR).parent / "private"))


def _accounts() -> Accounts:
    return Accounts(_private_root() / "accounts.json")


def _owned_registry() -> Registry:
    return Registry(_private_root() / "shops")


def current_user(authorization: str | None = Header(None)) -> str:
    token = authorization.split(" ", 1)[1] if authorization and authorization.lower().startswith("bearer ") else None
    user = _accounts().user_for(token)
    if not user:
        raise HTTPException(401, "please sign in")
    return user


def _entries(user: str) -> list[dict]:
    builtin = [{**s, "builtin": True} for s in list_shops(STATE["registry"].root)]
    own = [{**s, "builtin": False} for s in list_shops(_owned_registry().root) if s.get("owner") == user]
    return builtin + own


def _shop(shop_id: str, user: str, change: bool = False):
    entry = next((s for s in _entries(user) if s["id"] == shop_id), None)
    if entry is None:
        raise HTTPException(404, f"no shop called {shop_id!r}")
    if change and entry["builtin"]:
        raise HTTPException(403, "the built-in example shops can't be changed; add your own shop instead")
    key = ("b:" if entry["builtin"] else "o:") + shop_id
    if key not in STATE["shops"]:
        reg = STATE["registry"] if entry["builtin"] else _owned_registry()
        STATE["shops"][key] = reg.load(entry["ref"])
    return (*STATE["shops"][key], entry)


class Credentials(BaseModel):
    name: str
    password: str


class SignUp(Credentials):
    invite: str | None = None


@app.get("/site")
def site():
    """What the sign-in page needs to know: a notice to show, and whether sign-up needs a code."""
    return {"notice": os.environ.get("UPLIFT_NOTICE") or None,
            "invite_required": bool(os.environ.get("UPLIFT_SIGNUP_CODE"))}


def _save_accounts() -> None:
    cloud.push(_private_root(), _private_root() / "accounts.json")


@app.post("/auth/signup")
def sign_up(c: SignUp):
    code = os.environ.get("UPLIFT_SIGNUP_CODE")
    if code and not secrets.compare_digest((c.invite or "").strip(), code):
        raise HTTPException(403, "Ask the site owner for an invite code to create an account.")
    try:
        token = _accounts().sign_up(c.name, c.password)
    except AuthError as e:
        raise HTTPException(429 if e.args and "Too many" in e.args[0] else 400, str(e))
    _save_accounts()
    return {"token": token, "name": c.name.strip().lower()}


@app.post("/auth/login")
def sign_in(c: Credentials):
    try:
        token = _accounts().sign_in(c.name, c.password)
    except AuthError as e:
        raise HTTPException(429 if e.args and "Too many" in e.args[0] else 401, str(e))
    _save_accounts()
    return {"token": token, "name": c.name.strip().lower()}


@app.post("/auth/logout")
def sign_out(authorization: str | None = Header(None)):
    if authorization and authorization.lower().startswith("bearer "):
        _accounts().sign_out(authorization.split(" ", 1)[1])
        _save_accounts()
    return {"ok": True}


@app.get("/auth/me")
def me(user: str = Depends(current_user)):
    return {"name": user}


@app.get("/shops")
def shops(user: str = Depends(current_user)):
    out = []
    for s in _entries(user):
        _, card, _ = _shop(s["id"], user)
        out.append({k: v for k, v in s.items() if k != "owner"} | {
            "description": card["shop"]["description"], "headline": card["metrics"]["headline"],
            "n_rows": card["data"]["n_rows"], "details": len(card["spec"])})
    return out


@app.get("/shops/{shop_id}")
def shop(shop_id: str, user: str = Depends(current_user)):
    _, card, entry = _shop(shop_id, user)
    return {"id": shop_id, "builtin": entry["builtin"], **{k: card.get(k) for k in CARD_FIELDS}}


class ShopCustomer(BaseModel):
    values: dict = Field(default_factory=dict, description="details in the shop's own column names; leave out unknowns")
    offer: dict | None = Field(None, description="override the shop's order_value, margin, discount or contact_cost")


@app.post("/shops/{shop_id}/score")
def shop_score(shop_id: str, c: ShopCustomer, user: str = Depends(current_user)):
    model, card, _ = _shop(shop_id, user)
    offer = _money_settings(c.offer)
    return {**decide(model, card, dict(c.values), offer), "shop": shop_id}


def read_table(raw: bytes, filename: str = "") -> pd.DataFrame:
    """A customer file as a table. Accepts what shops actually export: CSV with
    commas, semicolons, tabs or pipes, UTF-8 (with or without Excel's BOM) or
    Windows-1252 text, and Excel workbooks (first sheet)."""
    if filename.lower().endswith((".xlsx", ".xlsm")) or raw[:4] == b"PK\x03\x04":
        return pd.read_excel(io.BytesIO(raw))
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("the file isn't text")
    if "\x00" in text[:4096]:
        raise ValueError("the file isn't text")
    first = text.splitlines()[0] if text.strip() else ""
    sep = max([",", ";", "\t", "|"], key=first.count) if first else ","
    return pd.read_csv(io.StringIO(text), sep=sep)


async def _read_csv(file: UploadFile) -> pd.DataFrame:
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"the file is larger than {MAX_UPLOAD_BYTES // 2**20} MB")
    try:
        df = read_table(raw, file.filename or "")
    except Exception as e:
        raise HTTPException(400, f"couldn't read this file as a CSV or Excel table: {e}")
    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(how="all")
    if df.empty:
        raise HTTPException(400, "the file has column names but no customers")
    return df


def _money_settings(raw: dict | None, budget=None) -> dict:
    """Offer / shop settings from a request, checked so that nonsense can't produce a plan:
    discount and margin are fractions (0.1 = 10%), money is not negative."""
    allowed = {"order_value", "margin", "discount", "contact_cost", "budget_share"}
    try:
        out = {k: float(v) for k, v in (raw or {}).items() if k in allowed and v not in (None, "")}
    except (TypeError, ValueError, AttributeError) as e:
        raise HTTPException(400, f"settings must be numbers: {e}")
    limits = {"discount": (0, 1, "a discount between 0% and 100%"), "margin": (0, 1, "a margin between 0% and 100%"),
              "order_value": (0, float("inf"), "an order value above 0"),
              "contact_cost": (0, float("inf"), "a contact cost of 0 or more"),
              "budget_share": (0, 1, "a budget share between 0 and 1")}
    for k, v in out.items():
        lo, hi, msg = limits[k]
        if not (lo <= v <= hi) or (k in ("order_value", "margin") and v == 0) or v != v:
            raise HTTPException(400, f"need {msg} (got {v:g} for {k})")
    if budget is not None and budget < 0:
        raise HTTPException(400, "the number of discounts can't be negative")
    return out


@app.post("/shops/inspect")
async def shop_inspect(file: UploadFile = File(...), user: str = Depends(current_user)):
    df = await _read_csv(file)
    cols = [{"name": c, "unique": int(df[c].nunique()), "missing": round(float(df[c].isna().mean()), 3),
             "examples": [str(v) for v in df[c].dropna().unique()[:4]]} for c in df.columns]
    return {"rows": len(df), "columns": cols, "suggested": suggest_roles(df)}


@app.post("/shops")
async def shop_create(file: UploadFile = File(...), config: str = Form(...), user: str = Depends(current_user)):
    """config (JSON): {"name", "mapping": {"treatment", "treated_value"?, "outcome",
    "positive_value"?, "features": [...]}, "settings": {...}}"""
    df = await _read_csv(file)
    try:
        cfg = json.loads(config)
        mapping, name = cfg["mapping"], cfg["name"].strip()
        currency = str((cfg.get("settings") or {}).get("currency") or "").strip()[:4]
        settings = {**_money_settings(cfg.get("settings")), "currency": currency}
        missing = [c for c in [mapping["treatment"], mapping["outcome"], *mapping["features"]] if c not in df]
    except (ValueError, KeyError, AttributeError) as e:
        raise HTTPException(400, f"bad config: {e}")
    if not name or missing or not mapping["features"]:
        raise HTTPException(400, f"need a name, at least one detail column, and columns that exist (missing: {missing})")
    if mapping["treatment"] == mapping["outcome"] or {mapping["treatment"], mapping["outcome"]} & set(mapping["features"]):
        raise HTTPException(400, "the coupon and purchase columns must be different and not used as details")
    if MAX_SHOPS and sum(1 for s in _entries(user) if not s["builtin"]) >= MAX_SHOPS:
        raise HTTPException(403, f"this site allows {MAX_SHOPS} shops per account; delete one to add another")
    if len(df) > MAX_TRAIN_ROWS:
        df = df.sample(MAX_TRAIN_ROWS, random_state=0)   # a random sample keeps the campaign random
    # Training takes seconds: run it off the event loop so other requests keep working.
    root = _owned_registry().root
    out = await run_in_threadpool(_heavy, train_shop, df, mapping, settings, name, registry=root, owner=user,
                                  taken={s["id"] for s in list_shops(STATE["registry"].root)})
    if out.get("ref"):
        cloud.push(_private_root(), root / "shops.json", root / "manifest.json", root / out["ref"].split("/")[0])
    return out


@app.patch("/shops/{shop_id}/settings")
def shop_settings(shop_id: str, body: dict, user: str = Depends(current_user)):
    """Change a shop's money settings (order value, margin, discount, contact cost, currency)
    without retraining: they only enter the profit sums, not the model."""
    _, card, entry = _shop(shop_id, user, change=True)
    new = _money_settings({k: v for k, v in body.items() if k in EDITABLE})
    if "currency" in body:
        new["currency"] = str(body["currency"] or "").strip()[:4]
    path = _owned_registry().root / entry["ref"] / "card.json"
    saved = json.loads(path.read_text())
    saved["settings"] = {**saved["settings"], **new}
    saved["settings_changed_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    path.write_text(json.dumps(saved, indent=2))
    cloud.push(_private_root(), path)
    STATE["shops"].pop("o:" + shop_id, None)
    return saved["settings"]


@app.delete("/shops/{shop_id}")
def shop_delete(shop_id: str, user: str = Depends(current_user)):
    """Delete one of your shops: its model, its sample list, and all its plans and results."""
    _, _, entry = _shop(shop_id, user, change=True)
    root = _owned_registry().root
    delete_shop(root, shop_id)
    shutil.rmtree(_plans_root(user) / shop_id, ignore_errors=True)
    cloud.remove(_private_root(), root / entry["ref"].split("/")[0], _plans_root(user) / shop_id)
    cloud.push(_private_root(), root / "shops.json", root / "manifest.json")
    STATE["shops"].pop("o:" + shop_id, None)
    return {"deleted": shop_id}


# -- plans and their measured results -----------------------------------------------

def _plans_root(user: str) -> Path:
    return _private_root() / "plans" / user


def _demo_plans_dir() -> Path:
    return Path(os.environ.get("UPLIFT_PLANS", Path(DEFAULT_DIR).parent / "plans"))


@app.post("/shops/{shop_id}/plan")
async def shop_plan(shop_id: str, file: UploadFile = File(...), config: str = Form("{}"),
                    user: str = Depends(current_user)):
    """config (JSON): {"budget": number of discounts (default: no limit),
    "offer": {"discount", "margin", "order_value", "contact_cost"} to override the shop's settings,
    "campaign": {detail: value} for campaign-level details such as timing,
    "holdout": share of chosen customers held back to measure the result (default 0.1),
    "columns": {detail the model uses: column in this file} when names differ}"""
    model, card, _ = _shop(shop_id, user)
    df = await _read_csv(file)
    try:
        cfg = json.loads(config)
        budget = None if cfg.get("budget") in (None, "") else int(cfg["budget"])
        offer_raw = {k: v for k, v in (cfg.get("offer") or {}).items() if k != "budget_share"}
        campaign = dict(cfg.get("campaign") or {})
        holdout = float(cfg.get("holdout", 0.1))
        columns = {str(k): str(v) for k, v in (cfg.get("columns") or {}).items() if v}
    except (ValueError, TypeError, AttributeError) as e:
        raise HTTPException(400, f"bad config: {e}")
    if not 0 <= holdout <= 0.5:
        raise HTTPException(400, "hold back between 0% and 50% of the chosen customers")
    offer = _money_settings(offer_raw, budget)
    names = [f["name"] for f in card["spec"]]
    if not (set(df.columns) | set(columns)) & set(names):
        raise HTTPException(400, {"message": "None of this file's column names match the details this shop's "
                                             "model uses. Match them below, or check you picked the right shop.",
                                  "file_columns": list(df.columns), "model_columns": names,
                                  "suggested": suggest_matches(names, list(df.columns))})
    result = await run_in_threadpool(_heavy, plan, model, card, df, budget, offer, campaign, holdout, columns,
                                     max_rows=MAX_PLAN_ROWS)
    plan_id = time.strftime("%Y%m%d-%H%M%S", time.gmtime()) + "-" + secrets.token_hex(2)
    folder = _plans_root(user) / shop_id
    save_latest(result, plan_id, folder, file.filename)
    pd.DataFrame({**{k: [r[k] for r in result["rows"]] for k in ("customer", "decision", "uplift", "expected_gain")},
                  "order_value": result.pop("_order_value"), "discount": result.pop("_discount"),
                  "margin": result.pop("_margin")}).to_csv(folder / f"{plan_id}.csv", index=False)
    cloud.push(_private_root(), folder / f"{plan_id}.json", folder / f"{plan_id}.csv")
    return {**result, "plan_id": plan_id}


def _plan_files(user: str, shop_id: str) -> list[Path]:
    folder = _plans_root(user) / shop_id
    return sorted(folder.glob("*.json"), reverse=True) if folder.exists() else []


@app.get("/shops/{shop_id}/plan")
def shop_latest_plan(shop_id: str, user: str = Depends(current_user)):
    """Your latest plan for this shop; for a built-in shop you haven't planned yet, its example plan."""
    _, _, entry = _shop(shop_id, user)
    files = [f for f in _plan_files(user, shop_id) if not f.name.endswith(".results.json")]
    if files:
        return {**json.loads(files[0].read_text()), "plan_id": files[0].stem}
    demo = _demo_plans_dir() / f"{shop_id}.json"
    if entry["builtin"] and demo.exists():
        return {**json.loads(demo.read_text()), "example": True}
    raise HTTPException(404, "no plan yet for this shop")


@app.get("/shops/{shop_id}/plans")
def shop_plans(shop_id: str, user: str = Depends(current_user)):
    _shop(shop_id, user)
    out = []
    for f in _plan_files(user, shop_id):
        if f.name.endswith(".results.json"):
            continue
        p = json.loads(f.read_text())
        res = f.with_name(f.stem + ".results.json")
        out.append({"plan_id": f.stem, "created_at": p["created_at"], "file": p.get("file"), "n": p["n"],
                    "sent": p["plan"]["customers"], "held_back": p.get("held_back", 0),
                    "expected_profit": p["plan"]["expected_profit"], "currency": p["settings"].get("currency", ""),
                    "results": json.loads(res.read_text()) if res.exists() else None})
    return out


@app.get("/shops/{shop_id}/plans/{plan_id}/list")
def shop_plan_list(shop_id: str, plan_id: str, user: str = Depends(current_user)):
    """The full plan (who to send to) as a CSV, to load into an email or SMS tool."""
    _shop(shop_id, user)
    path = _plans_root(user) / shop_id / f"{Path(plan_id).name}.csv"
    if not path.exists():
        raise HTTPException(404, "no such plan")
    return FileResponse(path, media_type="text/csv", filename=f"{shop_id}_plan_{plan_id}.csv")


@app.post("/shops/{shop_id}/plans/{plan_id}/results")
async def shop_results(shop_id: str, plan_id: str, file: UploadFile = File(...), config: str = Form("{}"),
                       user: str = Depends(current_user)):
    """After the campaign: a file saying which customers bought -> the campaign's measured effect.
    config (JSON): {"id_column", "outcome_column", "positive_value"} (guessed when left out)."""
    _shop(shop_id, user)
    folder = _plans_root(user) / shop_id
    plan_id = Path(plan_id).name
    if not (folder / f"{plan_id}.csv").exists():
        raise HTTPException(404, "no such plan")
    df = await _read_csv(file)
    try:
        cfg = json.loads(config)
    except ValueError as e:
        raise HTTPException(400, f"bad config: {e}")
    guess = guess_columns(df)
    id_col, out_col = cfg.get("id_column") or guess["id_column"], cfg.get("outcome_column") or guess["outcome_column"]
    if not id_col or not out_col or id_col not in df or out_col not in df:
        raise HTTPException(400, {"message": "Pick which column names the customer and which says whether they bought.",
                                  "file_columns": list(df.columns), "guess": guess})
    summary = json.loads((folder / f"{plan_id}.json").read_text())
    assignments = pd.read_csv(folder / f"{plan_id}.csv", dtype={"customer": str})
    try:
        r = measure(assignments, df, id_col, out_col, summary["settings"]["contact_cost"], cfg.get("positive_value"))
    except ValueError as e:
        raise HTTPException(400, str(e))
    if r["matched"] == 0:
        raise HTTPException(400, f"none of the customers in {id_col!r} are in this plan; check the column and the plan")
    r.update(id_column=id_col, outcome_column=out_col, file=file.filename, plan_expected_profit=summary["plan"]["expected_profit"],
             currency=summary["settings"].get("currency", ""),
             measured_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    (folder / f"{plan_id}.results.json").write_text(json.dumps(r, indent=1))
    cloud.push(_private_root(), folder / f"{plan_id}.results.json")
    return r


@app.get("/shops/{shop_id}/sample-list")
def shop_sample_list(shop_id: str, user: str = Depends(current_user)):
    _, card, entry = _shop(shop_id, user)
    root = STATE["registry"].root if entry["builtin"] else _owned_registry().root
    path = root / card["ref"] / "sample_customers.csv"
    if not path.exists():
        raise HTTPException(404, "this shop has no sample list")
    return FileResponse(path, media_type="text/csv", filename=f"{shop_id}_customers.csv")
