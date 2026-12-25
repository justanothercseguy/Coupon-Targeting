"""S-learner ("single model").

Fit ONE classifier f(x, t) with the treatment flag as an ordinary feature, then
    uplift(x) = f(x, t=1) - f(x, t=0)
i.e. ask the model the same question twice, flipping only the coupon.

Trade-off: simplest and uses all data, but a tree model may hardly ever split on t
(its effect is tiny next to strong features), which shrinks predicted uplift toward 0.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .base import UpliftModel, proba


class SLearner(UpliftModel):
    name = "s_learner"

    @staticmethod
    def _with_t(X: pd.DataFrame, t_value) -> pd.DataFrame:
        Xt = X.copy()
        Xt["treatment"] = t_value
        return Xt

    def fit(self, X, t, y):
        self.model_ = self._clf().fit(self._with_t(X, np.asarray(t)), y)
        return self

    def predict_outcomes(self, X):
        return proba(self.model_, self._with_t(X, 0)), proba(self.model_, self._with_t(X, 1))

    def predict_uplift(self, X):
        p0, p1 = self.predict_outcomes(X)
        return p1 - p0
