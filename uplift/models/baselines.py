"""Baselines every uplift model must beat."""
from __future__ import annotations

import numpy as np

from .base import UpliftModel, proba


class RandomTargeting(UpliftModel):
    """Random scores: the 'no skill' lower bound. Its Qini curve is the diagonal."""
    name = "random"

    def fit(self, X, t, y):
        return self

    def predict_uplift(self, X):
        return np.random.default_rng(self.seed).random(len(X))


class ResponseModel(UpliftModel):
    """The usual industry approach: predict P(buy | x) and target the highest.

    Trained on the TREATED group only, i.e. "who buys when we send a coupon".
    It ranks sure things and persuadables together (both buy when treated), which is
    exactly why it wastes coupons. Its score is P(buy), not an uplift; we still feed
    it to the uplift metrics because the question is how good its RANKING is.
    """
    name = "response"

    def __init__(self, train_on: str = "treated", **kw):
        super().__init__(**kw)
        self.train_on = train_on

    def fit(self, X, t, y):
        mask = (t == 1) if self.train_on == "treated" else np.ones(len(t), bool)
        self.model_ = self._clf().fit(X[mask], y[mask])
        return self

    def predict_uplift(self, X):
        return proba(self.model_, X)
