"""T-learner ("two models").

    mu1(x) = P(Y=1 | x) learned on treated people only
    mu0(x) = P(Y=1 | x) learned on control people only
    uplift(x) = mu1(x) - mu0(x)

Trade-off: no shrinkage of the treatment effect, but the two models' errors ADD.
On Criteo mu0 sees only ~15% of the data, so it is the noisy half.
"""
from __future__ import annotations

from .base import UpliftModel, proba


class TLearner(UpliftModel):
    name = "t_learner"

    def fit(self, X, t, y):
        self.mu1_ = self._clf().fit(X[t == 1], y[t == 1])
        self.mu0_ = self._clf().fit(X[t == 0], y[t == 0])
        return self

    def predict_uplift(self, X):
        return proba(self.mu1_, X) - proba(self.mu0_, X)
