"""Shared pieces for all models: the common interface and the base learners."""
from __future__ import annotations

import numpy as np
from lightgbm import LGBMClassifier, LGBMRegressor
from sklearn.linear_model import LogisticRegression

DEFAULT_LGBM = dict(n_estimators=300, learning_rate=0.05, num_leaves=31,
                    min_child_samples=200, subsample=0.8, subsample_freq=1,
                    colsample_bytree=0.8, verbose=-1)


def make_classifier(kind: str = "lgbm", seed: int = 0, **params):
    if kind == "lgbm":
        return LGBMClassifier(**{**DEFAULT_LGBM, **params}, random_state=seed)
    if kind == "logreg":
        return LogisticRegression(max_iter=1000, **params)
    raise ValueError(kind)


def make_regressor(kind: str = "lgbm", seed: int = 0, **params):
    if kind == "lgbm":
        return LGBMRegressor(**{**DEFAULT_LGBM, **params}, random_state=seed)
    raise ValueError(kind)


def proba(model, X) -> np.ndarray:
    """P(Y=1 | X) from a fitted binary classifier."""
    return model.predict_proba(X)[:, 1]


class UpliftModel:
    """Every model (baselines included) has the same two methods, so the evaluation
    code can treat them identically:
        fit(X, t, y)          -> self
        predict_uplift(X)     -> one score per row; higher = target first
    """
    name = "base"

    def __init__(self, base: str = "lgbm", seed: int = 0, **params):
        self.base, self.seed, self.params = base, seed, params

    def _clf(self):
        return make_classifier(self.base, self.seed, **self.params)

    def _reg(self):
        return make_regressor("lgbm", self.seed, **self.params)

    def fit(self, X, t, y):
        raise NotImplementedError

    def predict_uplift(self, X) -> np.ndarray:
        raise NotImplementedError

    def predict_outcomes(self, X) -> tuple[np.ndarray, np.ndarray]:
        """(P(outcome | no treatment), P(outcome | treatment)) per row.
        Models with two outcome models (T-, X-learner) keep them as mu0_ / mu1_;
        the S-learner overrides this. Used for segments in serving, not for ranking."""
        return proba(self.mu0_, X), proba(self.mu1_, X)
