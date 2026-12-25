"""Class transformation (Jaskowski & Jaroszewicz, 2012), with weights for unequal groups.

New label:  Z = 1 if (T=1 and Y=1) or (T=0 and Y=0), else 0.
            "treated and bought" or "not treated and didn't buy".

If T were a fair coin (P(T=1) = 1/2) and independent of x:
    P(Z=1 | x) = 1/2 * P(Y=1 | T=1, x) + 1/2 * P(Y=0 | T=0, x)
               = 1/2 * mu1(x) + 1/2 * (1 - mu0(x))
    =>  uplift(x) = mu1(x) - mu0(x) = 2 * P(Z=1 | x) - 1

Criteo is 85/15, not 50/50. Fix: give treated rows weight 0.5/p and control rows
weight 0.5/(1-p). Under those weights both groups count as half the data, so the
derivation above holds again. One classifier then estimates uplift directly.

Trade-off: elegant and one model, but with rare outcomes Z is mostly "control didn't
buy" vs "treated didn't buy" noise, and the weights add variance.
"""
from __future__ import annotations

import numpy as np

from .base import UpliftModel, proba


class ClassTransformation(UpliftModel):
    name = "class_transformation"

    def fit(self, X, t, y):
        t, y = np.asarray(t), np.asarray(y)
        z = (t == y).astype(int)  # (1,1) or (0,0) -> 1
        p = t.mean()
        w = np.where(t == 1, 0.5 / p, 0.5 / (1 - p))
        self.model_ = self._clf().fit(X, z, sample_weight=w)
        return self

    def predict_uplift(self, X):
        return 2 * proba(self.model_, X) - 1
