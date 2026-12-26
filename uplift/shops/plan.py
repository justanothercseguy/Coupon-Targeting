"""Plan a discount campaign for a shop's current customer list.

Input: the shop's customers today (same detail columns as its past campaign; extra
columns are ignored, missing ones are treated as unknown) and a budget.
Output, per customer: send or skip, their likely type, the expected gain of sending,
and the main reason. Plus totals for the plan and two comparisons a shop owner cares
about: sending to everyone, and the usual approach of sending to the customers most
likely to buy.

How customers are chosen:
    expected gain = extra purchases x order value x margin
                    - discount paid on every coupon sale - contact cost   (see decide.py)
    sort by expected gain, send to the best ones while the gain is positive,
    up to the budget (a number of discounts).
All money figures are estimates from the model and the shop's settings.
"""
from __future__ import annotations

import difflib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .decide import segment
from .spec import FeatureSpec, as_binary, slug

TYPE_LABEL = {"persuadable": "Worth a discount", "sure_thing": "Would buy anyway",
              "lost_cause": "Unlikely either way", "sleeping_dog": "Better left alone"}
MAX_ROWS = 200_000
REASON_ROWS = 20_000   # main reason is computed for at most this many customers (it costs a prediction per detail)


def _show(v) -> str:
    """A detail's value as a person would write it: 3 not 3.0, 0.24 not 0.2400001."""
    if isinstance(v, (float, np.floating)):
        return f"{v:.0f}" if float(v).is_integer() else f"{v:.2f}".rstrip("0")
    return str(v)


def _n(k: int, word: str) -> str:
    return f"{k:,} {word}" + ("" if k == 1 else "s")


def _id_column(customers: pd.DataFrame, names: list[str]) -> str | None:
    """The column that names each customer (customer_id, id, email, ...), if any."""
    return next((c for c in customers.columns if c not in names and
                 ("id" in slug(c).split("_") or slug(c) in {"id", "email", "customer", "customer_email"})), None)


def _main_reasons(model, spec: FeatureSpec, frame: pd.DataFrame, tau: np.ndarray) -> list[str]:
    """For each customer, the detail whose 'typical value' swap moves their uplift most."""
    n, fields = len(frame), spec.fields
    batches = [frame.assign(**{f.name: f.typical}) for f in fields]
    swapped = np.column_stack([model.predict_uplift(spec.encode(b)) for b in batches])  # n x fields
    effect = tau[:, None] - swapped
    given = np.column_stack([frame[f.name].notna().to_numpy() if f.name in frame else np.zeros(n, bool) for f in fields])
    effect = np.where(given, effect, 0.0)
    best = np.abs(effect).argmax(axis=1)
    out = []
    for i, j in enumerate(best):
        e = effect[i, j]
        if abs(e) < 0.002:
            out.append("Close to the typical customer")
            continue
        f = fields[j]
        out.append(f"{f.label}: {_show(frame.iloc[i][f.name])} ({'+' if e > 0 else '−'}{abs(e) * 100:.1f} pts)")
    return out


def check_list(spec: FeatureSpec, customers: pd.DataFrame, id_col: str | None, truncated: int,
               max_rows: int = MAX_ROWS) -> tuple[pd.DataFrame, list[str]]:
    """Clean what can be cleaned in a customer list and say what was done, in plain words.
    Nothing is silently dropped or guessed: unreadable values become 'unknown'."""
    notes, out = [], customers.copy()
    if truncated:
        notes.append(f"Only the first {max_rows:,} customers were planned; {truncated:,} more were left out. "
                     "Split the list to plan the rest.")
    if id_col:
        dup = out[id_col].duplicated(keep="first") & out[id_col].notna()
        if dup.any():
            out = out[~dup]
            notes.append(f"{_n(int(dup.sum()), 'repeated customer ID')} ({id_col}) were removed; each customer is planned once.")
    for f in spec.fields:
        if f.name not in out:
            continue
        s = out[f.name]
        if f.kind == "number":
            v = pd.to_numeric(s, errors="coerce")
            bad = v.isna() & s.notna() & (s.astype(str).str.strip() != "")
            if bad.any():
                examples = ", ".join(repr(x) for x in s[bad].astype(str).unique()[:3])
                notes.append(f"{f.label}: {_n(int(bad.sum()), 'value')} that aren't numbers (e.g. {examples}); treated as unknown.")
            neg = v < 0
            if f.low is not None and f.low >= 0 and neg.any():
                v = v.mask(neg)
                notes.append(f"{f.label}: {_n(int(neg.sum()), 'negative value')}, which this detail can't have; treated as unknown.")
            out[f.name] = v
        elif f.kind == "yesno":
            bad = as_binary(s).isna() & s.notna() & (s.astype(str).str.strip() != "")
            if bad.any():
                examples = ", ".join(repr(x) for x in s[bad].astype(str).unique()[:3])
                notes.append(f"{f.label}: {_n(int(bad.sum()), 'value')} that aren't yes/no (e.g. {examples}); treated as unknown.")
        elif f.kind == "category":
            text = s.dropna().astype(str).str.strip()
            new = text[~text.isin([str(o) for o in f.options]) & (text != "")]
            if len(new):
                examples = ", ".join(repr(x) for x in new.unique()[:3])
                notes.append(f"{f.label}: {_n(len(new), 'value')} the model hasn't seen (e.g. {examples}); "
                             "treated as none of the known ones.")
    return out.reset_index(drop=True), notes


def suggest_matches(model_columns: list[str], file_columns: list[str]) -> dict:
    """For each detail the list lacks, the most similar unused column name (if any is close)."""
    norm = {c: slug(c).replace("_", "") for c in file_columns}
    out, taken = {}, set()
    for m in model_columns:
        target = slug(m).replace("_", "")
        best = max(((difflib.SequenceMatcher(None, target, v).ratio(), c) for c, v in norm.items() if c not in taken),
                   default=(0, None))
        if best[0] >= 0.6:
            out[m] = best[1]
            taken.add(best[1])
    return out


def plan(model, card: dict, customers: pd.DataFrame, budget: int | None = None, offer: dict | None = None,
         campaign: dict | None = None, holdout: float = 0.0, columns: dict | None = None, seed: int | None = None,
         max_rows: int = MAX_ROWS) -> dict:
    """`campaign`: values for campaign-level details (e.g. season) that apply to everyone.
    `holdout`: share of the chosen customers held back at random (not sent a discount), so the
    campaign's real effect can be measured afterwards (see results.py).
    `columns`: {detail the model uses: column in this list} when the list names things differently."""
    spec = FeatureSpec.from_json(card["spec"])
    if columns:
        customers = customers.rename(columns={v: k for k, v in columns.items() if v in customers and k != v})
    settings = {**card["settings"], **{k: v for k, v in (offer or {}).items() if v is not None}}
    truncated = max(0, len(customers) - max_rows)
    customers = customers.head(max_rows).reset_index(drop=True)
    names = [f.name for f in spec.fields]
    id_col = _id_column(customers, names)
    customers, warnings = check_list(spec, customers, id_col, truncated, max_rows)
    offer_cols = set(card.get("offer_columns", {}).values())
    campaign = {k: v for k, v in (campaign or {}).items() if k in names and v not in (None, "")}
    missing = [c for c in names if c not in customers and c not in offer_cols and c not in campaign]
    frame = customers.reindex(columns=names)
    for col, value in campaign.items():                       # same for every customer
        frame[col] = value

    # Offer details that are model inputs: use the list's values if given, else the settings.
    discount = pd.Series(settings["discount"], index=frame.index, dtype=float)
    margin = pd.Series(settings["margin"], index=frame.index, dtype=float)
    for key, col in card.get("offer_columns", {}).items():
        given = pd.to_numeric(frame[col], errors="coerce")
        if offer and offer.get(key) is not None:            # the plan's offer overrides the list
            given = pd.Series(np.nan, index=frame.index)
        frame[col] = given.fillna(settings[key] * 100)
        (discount if key == "discount" else margin)[:] = frame[col].to_numpy() / 100

    X = spec.encode(frame)
    tau = model.predict_uplift(X)
    p0 = model.predict_outcomes(X)[0]
    p1 = np.clip(p0 + tau, 0, 1)
    ov_col = card.get("order_value_column")
    order_value = pd.to_numeric(frame[ov_col], errors="coerce").fillna(settings["order_value"]).to_numpy() \
        if ov_col else np.full(len(frame), settings["order_value"])
    extra = tau * order_value * margin.to_numpy()
    cost = p1 * order_value * discount.to_numpy()
    gain = extra - cost - settings["contact_cost"]

    n = len(frame)
    budget = n if budget is None else max(0, min(int(budget), n))
    order = np.argsort(-gain)
    chosen = order[:budget]
    chosen = chosen[gain[chosen] > 0]
    send = np.zeros(n, bool)
    send[chosen] = True
    # Comparison group: a random share of the chosen customers is held back. Random, so the
    # only difference between the two groups is the discount: comparing their purchase rates
    # after the campaign measures what the discounts really did.
    held = np.zeros(n, bool)
    n_hold = int(round(holdout * send.sum()))
    if n_hold:
        rng = np.random.default_rng(seed)
        held[rng.choice(chosen, n_hold, replace=False)] = True
        send &= ~held

    rules = card["decision_rules"]
    types = np.array([segment(t, p, rules) for t, p in zip(tau, p0)])

    # Comparisons for the same number of discounts.
    k = int((send | held).sum())
    likely = np.argsort(-p0)[:k]

    def totals(mask_or_idx):
        idx = np.flatnonzero(mask_or_idx) if np.asarray(mask_or_idx).dtype == bool else np.asarray(mask_or_idx)
        return {"customers": int(len(idx)), "extra_purchases": float(tau[idx].sum()),
                "discount_cost": float(cost[idx].sum()), "extra_profit": float(extra[idx].sum()),
                "contact_cost": float(settings["contact_cost"] * len(idx)), "expected_profit": float(gain[idx].sum()),
                "would_buy_anyway": int((types[idx] == "sure_thing").sum())}

    curve_k = np.unique(np.linspace(0, n, min(n, 60) + 1).astype(int))
    cum = np.concatenate([[0.0], np.cumsum(gain[order])])

    reasons = [""] * n
    if n:
        top = order[:REASON_ROWS]
        for i, r in zip(top, _main_reasons(model, spec, frame.iloc[top].reset_index(drop=True), tau[top])):
            reasons[i] = r

    rows = pd.DataFrame({
        "customer": customers[id_col].astype(str) if id_col else (customers.index + 1).astype(str),
        "decision": np.select([send, held], ["Send discount", "Hold back (comparison)"], "Skip"), "type": [TYPE_LABEL[t] for t in types],
        "chance_without": p0.round(4), "chance_with": p1.round(4), "uplift": tau.round(4),
        "expected_gain": gain.round(2), "main_reason": reasons})
    rows = rows.iloc[order].reset_index(drop=True)

    return {
        "shop": card["shop"]["name"], "simulated": card.get("simulated", False), "trust": card["trust"]["level"],
        "settings": settings, "budget": budget, "n": n, "missing_columns": missing, "warnings": warnings,
        "unused_columns": (unused := [c for c in customers.columns if c not in names and c != id_col]),
        "suggested_matches": suggest_matches(missing, unused),
        "types": {TYPE_LABEL[t]: int((types == t).sum()) for t in TYPE_LABEL},
        "plan": totals(send), "held_back": int(held.sum()), "holdout": holdout, "send_everyone": totals(np.arange(n)), "most_likely_buyers": totals(likely),
        "curve": {"sent": curve_k.tolist(), "profit": cum[curve_k].round(2).tolist()},
        "rows": rows.to_dict("records"),
        "_order_value": order_value[order].round(2).tolist(),
        "_discount": discount.to_numpy()[order].round(4).tolist(),
        "_margin": margin.to_numpy()[order].round(4).tolist(),
    }


def save_latest(result: dict, shop_id: str, plans_dir: Path, filename: str = "") -> None:
    """Keep a summary of a shop's latest plan (totals + top 10 customers) for its dashboard."""
    plans_dir = Path(plans_dir)
    plans_dir.mkdir(parents=True, exist_ok=True)
    summary = {k: v for k, v in result.items() if k != "rows" and not k.startswith("_")}
    summary.update(top=result["rows"][:10], created_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), file=filename)
    (plans_dir / f"{shop_id}.json").write_text(json.dumps(summary, indent=1))
