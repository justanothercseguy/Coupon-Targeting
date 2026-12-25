"""The live form's feature builder must reproduce the training columns exactly."""
import numpy as np
import pytest

from uplift.readable import hillstrom_features, spend_band


def test_spend_band_edges():
    # band includes its lower edge, as in the raw Hillstrom data
    assert [spend_band(v) for v in (29.99, 99.99, 100.0, 349.96, 350.01, 1000.15)] == [0, 0, 1, 2, 3, 6]


def test_rejects_unknown_categories():
    with pytest.raises(ValueError):
        hillstrom_features(3, 120, True, False, False, "mars", "web")


def test_matches_dataset_columns():
    from uplift.data.datasets import DATA_HOME
    if not any(DATA_HOME.glob("**/*hillstrom*")) and not any(DATA_HOME.glob("**/*hillstorm*")):
        pytest.skip("Hillstrom data not downloaded")
    from sklift.datasets import fetch_hillstrom
    from uplift.data.datasets import load_hillstrom
    raw = fetch_hillstrom(data_home=str(DATA_HOME), target_col="visit").data
    d = load_hillstrom()  # women's email vs no email, one-hot columns used in training
    arm = fetch_hillstrom(data_home=str(DATA_HOME), target_col="visit").treatment
    raw = raw.loc[arm.isin(["Womens E-Mail", "No E-Mail"]).to_numpy()].reset_index(drop=True)
    zip_map = {"Surburban": "suburban", "Urban": "urban", "Rural": "rural"}
    rebuilt = np.array([[hillstrom_features(r.recency, r.history, r.mens, r.womens, r.newbie,
                                            zip_map[r.zip_code], r.channel)[c] for c in d.X.columns]
                        for r in raw.itertuples()], dtype="float32")
    np.testing.assert_array_equal(rebuilt, d.X.to_numpy())
