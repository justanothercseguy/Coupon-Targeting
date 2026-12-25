"""Which columns of a shop's data are features, and how to turn them into model input.

Every shop's data looks different, so nothing here is hard-coded to one dataset.
A FeatureSpec is learned from the shop's past-campaign table and saved with its model:

    numeric      -> used as-is (missing stays NaN: LightGBM learns what "unknown" means)
    yes/no       -> 1.0 / 0.0
    categorical  -> one column per category (all NaN if the value is missing,
                    all 0 if it's a category the shop never had before)

The same spec encodes the training table and, later, a single customer typed into the
form, so both always produce identical columns.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

YES = {"1", "yes", "y", "true", "t"}
NO = {"0", "no", "n", "false", "f"}
MAX_CATEGORIES = 30          # more distinct values than this -> probably an ID or free text
ID_HINTS = re.compile(r"(^|_)(id|uuid|email|phone|name)($|_)")


def slug(text: str) -> str:
    """Column name safe for LightGBM: lowercase letters, digits and _ only."""
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_") or "col"


def as_binary(series: pd.Series, positive=None) -> pd.Series:
    """Map a yes/no style column to 1/0 (NaN if unreadable).
    `positive` names the value that means "yes" when the column uses other labels."""
    s = series.astype(str).str.strip().str.lower()
    if positive is not None:
        return pd.Series(np.where(series.isna(), np.nan, (s == str(positive).strip().lower()).astype(float)),
                         index=series.index)
    out = pd.Series(np.nan, index=series.index)
    out[s.isin(YES)] = 1.0
    out[s.isin(NO)] = 0.0
    return out


def is_binary(series: pd.Series) -> bool:
    values = set(series.dropna().astype(str).str.strip().str.lower())
    return 0 < len(values) <= 2 and values <= (YES | NO)


@dataclass
class Field:
    name: str                  # column name in the shop's file
    kind: str                  # "number", "yesno" or "category"
    label: str = ""            # shown on the form
    group: str = "more"        # "essential", "activity", "offer" or "more" (form layout only)
    options: list = field(default_factory=list)     # categories, for kind == "category"
    typical: object = None     # median / most common value: the "average customer"
    low: float | None = None   # 1st and 99th percentile, for form sliders and range checks
    high: float | None = None
    help: str = ""


@dataclass
class FeatureSpec:
    fields: list[Field]

    # -- learning the spec from a table -------------------------------------------
    @classmethod
    def infer(cls, df: pd.DataFrame, columns: list[str]) -> "FeatureSpec":
        fields = []
        for col in columns:
            s = df[col]
            label = str(col).replace("_", " ").strip().capitalize()
            if is_binary(s):
                yes = as_binary(s)
                fields.append(Field(col, "yesno", label, typical=bool(yes.mean() >= 0.5)))
            elif pd.api.types.is_numeric_dtype(s):
                v = pd.to_numeric(s, errors="coerce")
                fields.append(Field(col, "number", label, typical=float(v.median()),
                                    low=float(v.quantile(0.01)), high=float(v.quantile(0.99))))
            else:
                counts = s.dropna().astype(str).value_counts()
                fields.append(Field(col, "category", label, options=list(counts.index[:MAX_CATEGORIES]),
                                    typical=str(counts.index[0]) if len(counts) else None))
        return cls(fields)

    # -- encoding -------------------------------------------------------------------
    def columns(self) -> list[str]:
        out = []
        for f in self.fields:
            if f.kind == "category":
                out += [f"{slug(f.name)}__{slug(o)}" for o in f.options]
            else:
                out.append(slug(f.name))
        return out

    def encode(self, df: pd.DataFrame) -> pd.DataFrame:
        """Table (or one-row table) in the shop's own columns -> model input.
        Missing columns are treated as unknown, never as an error."""
        cols = {}
        for f in self.fields:
            s = df[f.name] if f.name in df else pd.Series(np.nan, index=df.index)
            if f.kind == "number":
                cols[slug(f.name)] = pd.to_numeric(s, errors="coerce")
            elif f.kind == "yesno":
                cols[slug(f.name)] = as_binary(s) if s.dtype != bool else s.astype(float)
            else:
                text = s.astype(str).str.strip()
                missing = s.isna() | (text == "")
                for o in f.options:
                    cols[f"{slug(f.name)}__{slug(o)}"] = np.where(missing, np.nan, (text == str(o)).astype(float))
        return pd.DataFrame(cols, index=df.index)[self.columns()].astype("float32")

    def typical_row(self) -> dict:
        return {f.name: f.typical for f in self.fields}

    # -- saving with the model card -------------------------------------------------
    def to_json(self) -> list[dict]:
        return [asdict(f) for f in self.fields]

    @classmethod
    def from_json(cls, items: list[dict]) -> "FeatureSpec":
        return cls([Field(**f) for f in items])


def suggest_roles(df: pd.DataFrame) -> dict:
    """Guess which column is the coupon flag, which is the outcome and which are IDs,
    from names and values. Only a suggestion: the user confirms it on the site."""
    names = {c: slug(c) for c in df.columns}

    def find(words):
        for c, n in names.items():
            if any(w in n for w in words) and df[c].nunique(dropna=True) == 2:
                return c
        return None

    treatment = find(["coupon", "treat", "offer", "promo", "voucher", "sent", "email", "group", "variant"])
    outcome = find(["bought", "purchase", "convert", "conversion", "order", "visit", "buy", "redeem", "outcome", "target"])
    if outcome == treatment:
        outcome = None
    ids = [c for c, n in names.items()
           if ID_HINTS.search(n) or (df[c].dtype == object and df[c].nunique() > MAX_CATEGORIES)
           or (pd.api.types.is_integer_dtype(df[c]) and df[c].is_unique and len(df) > 50)]
    features = [c for c in df.columns if c not in {treatment, outcome, *ids}]
    return {"treatment": treatment, "outcome": outcome, "ignore": ids, "features": features}
