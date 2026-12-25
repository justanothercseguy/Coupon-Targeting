"""Train/test split stratified on the (treatment, outcome) pair.

Why stratify on BOTH? Conversion is rare (~0.3% on Criteo) and the control group is
small (~15%), so the rarest cell, "control AND converted", has only a few hundred rows.
A plain random split could leave the test set with noticeably fewer of them, which
would distort every uplift estimate. Stratifying on the 4 combinations keeps each
cell's share identical in train and test.
"""
from __future__ import annotations

import numpy as np
from sklearn.model_selection import train_test_split

from .datasets import UpliftData, take


def split_indices(t, y, test_size: float = 0.3, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Row indices of the train and test halves (sorted)."""
    strata = np.asarray(t).astype(int) * 2 + np.asarray(y).astype(int)  # one per (T, Y) cell
    idx = np.arange(len(strata))
    tr, te = train_test_split(idx, test_size=test_size, random_state=seed, stratify=strata)
    return np.sort(tr), np.sort(te)


def stratified_split(data: UpliftData, test_size: float = 0.3, seed: int = 0
                     ) -> tuple[UpliftData, UpliftData]:
    tr, te = split_indices(data.t, data.y, test_size, seed)
    return take(data, tr), take(data, te)
