"""FastAPI scoring service.

    GET  /health          liveness + which model version is loaded
    GET  /model           the model card (metrics, decision rules, data info)
    POST /score           one customer  -> uplift, segment, decision
    POST /score/batch     up to 10,000 customers in one call
    POST /score/readable  one NEW customer described in plain terms (months since last
                          purchase, spend, ...), scored by the Hillstrom model

The production model is loaded ONCE at startup (lifespan), not per request: loading
takes far longer than scoring. Set UPLIFT_REGISTRY to point at another registry folder.
Run: uvicorn api.main:app --port 8000
"""
from __future__ import annotations

import os
import time
from contextlib import asynccontextmanager
from typing import Literal

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from uplift.pipeline.registry import DEFAULT_DIR, Registry
from uplift.readable import hillstrom_features
from uplift.serving import score_frame

STATE: dict = {}
MAX_BATCH = 10_000


@asynccontextmanager
async def lifespan(app: FastAPI):
    reg = Registry(os.environ.get("UPLIFT_REGISTRY", DEFAULT_DIR))
    t0 = time.perf_counter()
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
    allow_methods=["GET", "POST"], allow_headers=["Content-Type"])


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
