"""X-learner (Kunzel et al., 2019), built for unequal treated/control groups.

Stage 1  outcome models, as in the T-learner:
         mu1 on treated, mu0 on control.
Stage 2  imputed individual effects, each using the OTHER group's model:
         treated person:  D1 = Y - mu0(x)     (what they did - what they'd likely do without)
         control person:  D0 = mu1(x) - Y     (what they'd likely do with - what they did)
         then fit regressors tau1 on (x, D1) for treated and tau0 on (x, D0) for control.
Stage 3  blend with the propensity e(x) = P(T=1 | x):
         uplift(x) = e(x) * tau0(x) + (1 - e(x)) * tau1(x)

In a randomized trial e(x) is KNOWN and constant: the treatment share (0.85 on Criteo).
So we pass it in rather than estimating it. With e = 0.85 the blend trusts tau0 most.
tau0 is fitted on the small control group, but its targets come from mu1, which was
learned on the large treated group and is accurate: the small group borrows strength.
"""
from __future__ import annotations

import numpy as np

from .base import UpliftModel, proba


class XLearner(UpliftModel):
    name = "x_learner"

    def __init__(self, propensity: float | None = None, **kw):
        super().__init__(**kw)
        self.propensity = propensity  # None -> use the treated share of the training data

    def fit(self, X, t, y):
        t, y = np.asarray(t), np.asarray(y, float)
        Xt, Xc = X[t == 1], X[t == 0]
        # stage 1
        self.mu1_ = self._clf().fit(Xt, y[t == 1])
        self.mu0_ = self._clf().fit(Xc, y[t == 0])
        # stage 2
        d1 = y[t == 1] - proba(self.mu0_, Xt)
        d0 = proba(self.mu1_, Xc) - y[t == 0]
        self.tau1_ = self._reg().fit(Xt, d1)
        self.tau0_ = self._reg().fit(Xc, d0)
        # stage 3 weight
        self.e_ = float(t.mean()) if self.propensity is None else float(self.propensity)
        return self

    def predict_uplift(self, X):
        return self.e_ * self.tau0_.predict(X) + (1 - self.e_) * self.tau1_.predict(X)
