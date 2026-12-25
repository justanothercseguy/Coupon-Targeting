"""Dataset loaders.

Every loader returns an `UpliftData` with the same four parts, so the rest of the
code never needs to know which dataset it is working on:

    X  : features (pandas DataFrame)
    t  : treatment assignment, 0/1 (numpy array)
    y  : binary outcome, 0/1 (numpy array)
    tau: the TRUE individual uplift, only for synthetic data (None for real data)

scikit-uplift is used here only to download the files (as the brief allows).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

DATA_HOME = Path(__file__).resolve().parents[2] / "data"


@dataclass
class UpliftData:
    X: pd.DataFrame
    t: np.ndarray
    y: np.ndarray
    tau: np.ndarray | None = None
    name: str = ""
    mu0: np.ndarray | None = None  # synthetic only: true P(buy | no coupon)

    def __len__(self) -> int:
        return len(self.y)

    @property
    def treated_share(self) -> float:
        """P(T=1). In a randomized trial this IS the propensity score e(x) for everyone."""
        return float(self.t.mean())


def load_criteo(target: str = "conversion", sample_frac: float | None = None,
                full: bool = False, seed: int = 0) -> UpliftData:
    """Criteo Uplift Prediction dataset (randomized ad experiment).

    We use `treatment` (the random assignment) as T, NOT `exposure` (whether an ad was
    actually shown). Exposure depends on things like winning an ad auction, so it is
    not random; assignment is. This gives the intent-to-treat effect.

    full=False downloads the official 10% sample (~1.4M rows) for development.
    """
    X, t, y = _criteo_arrays(target, full)
    data = UpliftData(X=X, t=t, y=y, name=f"criteo-{target}")
    if sample_frac is not None and sample_frac < 1.0:
        data = subsample(data, sample_frac, seed)
    return data


def _criteo_arrays(target: str, full: bool):
    """Read the Criteo CSV once, then cache features/treatment/outcome as .npy files.
    Parsing the 14M-row CSV takes minutes; loading the cache takes seconds."""
    cache = DATA_HOME / f"criteo_{'full' if full else '10pct'}_cache"
    cols = [f"f{i}" for i in range(12)]
    if not (cache / f"{target}.npy").exists():
        from sklift.datasets import fetch_criteo  # downloader only

        cache.mkdir(parents=True, exist_ok=True)
        ds = fetch_criteo(data_home=str(DATA_HOME), percent10=not full,
                          target_col=target, treatment_col="treatment")
        np.save(cache / "X.npy", ds.data[cols].to_numpy(np.float32))
        np.save(cache / "treatment.npy", np.asarray(ds.treatment, dtype=np.int8))
        np.save(cache / f"{target}.npy", np.asarray(ds.target, dtype=np.int8))
    X = pd.DataFrame(np.load(cache / "X.npy"), columns=cols)
    return X, np.load(cache / "treatment.npy"), np.load(cache / f"{target}.npy")


def load_hillstrom(target: str = "visit", treatment_arm: str = "Womens E-Mail") -> UpliftData:
    """Hillstrom (MineThatData) email experiment, 64,000 customers.

    The trial has three arms: Mens E-Mail, Womens E-Mail, No E-Mail. For binary uplift
    we keep one email arm vs the no-email control and drop the other arm.
    Categorical features are one-hot encoded so any model can read them.
    """
    from sklift.datasets import fetch_hillstrom  # downloader only

    ds = fetch_hillstrom(data_home=str(DATA_HOME), target_col=target)
    arm = ds.treatment
    keep = arm.isin([treatment_arm, "No E-Mail"]).to_numpy()
    X = ds.data.loc[keep].reset_index(drop=True)
    X = pd.get_dummies(X, columns=["history_segment", "zip_code", "channel"],
                       dtype="float32").astype("float32")
    # LightGBM rejects names like "history_segment_1) $0 - $100": keep [a-z0-9_] only
    X.columns = X.columns.str.lower().str.replace(r"[^a-z0-9]+", "_", regex=True).str.strip("_")
    t = (arm[keep] == treatment_arm).to_numpy().astype(np.int8)
    y = np.asarray(ds.target[keep], dtype=np.int8)
    return UpliftData(X=X, t=t, y=y, name=f"hillstrom-{target}")


def make_synthetic(n: int = 100_000, n_features: int = 8, treated_share: float = 0.85,
                   seed: int = 0, effect_scale: float = 1.0) -> UpliftData:
    """Synthetic randomized trial where we KNOW each person's true uplift.

    Design (all four customer groups appear):
      base rate  mu0(x) = sigmoid(-2.5 + 1.0*x0 + 0.5*x1)        -> who buys anyway
      true uplift tau(x) = 0.06*sigmoid(3*x2) - 0.03*1[x3 > 1.2] -> persuadables (x2 high)
                                                                     and sleeping dogs (x3 high)
      mu1(x) = clip(mu0(x) + tau(x), 0, 1)
    Treatment is a coin flip with P(T=1) = treated_share, just like the real trials.
    effect_scale multiplies tau (the website's campaign replay uses 4x so the effect is
    visible with a few hundred dots; experiments use 1x).
    Note x0/x1 (who buys) are deliberately different from x2/x3 (who is persuaded):
    a buy-likelihood model will rank sure things first, an uplift model should not.
    """
    rng = np.random.default_rng(seed)
    Xa = rng.normal(size=(n, n_features)).astype("float32")
    sig = lambda z: 1.0 / (1.0 + np.exp(-z))
    mu0 = sig(-2.5 + 1.0 * Xa[:, 0] + 0.5 * Xa[:, 1])
    tau_raw = effect_scale * (0.06 * sig(3.0 * Xa[:, 2]) - 0.03 * (Xa[:, 3] > 1.2))
    mu1 = np.clip(mu0 + tau_raw, 0.0, 1.0)
    tau = mu1 - mu0  # exact true uplift after clipping
    t = (rng.random(n) < treated_share).astype(np.int8)
    p = np.where(t == 1, mu1, mu0)
    y = (rng.random(n) < p).astype(np.int8)
    X = pd.DataFrame(Xa, columns=[f"x{i}" for i in range(n_features)])
    return UpliftData(X=X, t=t, y=y, tau=tau, name="synthetic", mu0=mu0)


def subsample(data: UpliftData, frac: float, seed: int = 0) -> UpliftData:
    rng = np.random.default_rng(seed)
    idx = np.sort(rng.choice(len(data), size=int(len(data) * frac), replace=False))
    return take(data, idx)


def take(data: UpliftData, idx: np.ndarray) -> UpliftData:
    return UpliftData(
        X=data.X.iloc[idx].reset_index(drop=True), t=data.t[idx], y=data.y[idx],
        tau=None if data.tau is None else data.tau[idx], name=data.name,
        mu0=None if data.mu0 is None else data.mu0[idx],
    )


LOADERS = {"criteo": load_criteo, "hillstrom": load_hillstrom, "synthetic": make_synthetic}


def load(name: str, **kwargs) -> UpliftData:
    return LOADERS[name](**kwargs)
