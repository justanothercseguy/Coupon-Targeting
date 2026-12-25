"""Turn a customer's readable details into the Hillstrom model's feature columns.

The live "Score a new customer" form sends details a person can type (months since
last purchase, amount spent, ...). The model was trained on the one-hot columns that
`load_hillstrom` builds, so this module rebuilds exactly those columns. A test checks
that it reproduces the dataset's own columns for every row.
"""
from __future__ import annotations

import numpy as np

ZIP_CODES = ("urban", "suburban", "rural")
CHANNELS = ("web", "phone", "multichannel")

# Hillstrom's spend bands. The raw data puts e.g. $100.00 in band 2 and $200.00 in
# band 3, so each band includes its lower edge: [0,100), [100,200), ...
SPEND_EDGES = (100, 200, 350, 500, 750, 1000)
SPEND_COLUMNS = ("history_segment_1_0_100", "history_segment_2_100_200",
                 "history_segment_3_200_350", "history_segment_4_350_500",
                 "history_segment_5_500_750", "history_segment_6_750_1_000",
                 "history_segment_7_1_000")


def spend_band(history: float) -> int:
    """0-based index of the spend band that `history` dollars falls in."""
    return int(np.searchsorted(SPEND_EDGES, history, side="right"))


def hillstrom_features(recency: int, history: float, mens: bool, womens: bool,
                       newbie: bool, zip_code: str, channel: str) -> dict[str, float]:
    """Readable details -> {column name: value}, same columns as load_hillstrom."""
    zip_code, channel = zip_code.lower(), channel.lower()
    if zip_code not in ZIP_CODES:
        raise ValueError(f"zip_code must be one of {ZIP_CODES}")
    if channel not in CHANNELS:
        raise ValueError(f"channel must be one of {CHANNELS}")
    row = {"recency": float(recency), "history": float(history), "mens": float(mens),
           "womens": float(womens), "newbie": float(newbie)}
    band = spend_band(history)
    row.update({c: float(i == band) for i, c in enumerate(SPEND_COLUMNS)})
    # the raw data spells it "Surburban", so the trained column is "zip_code_surburban"
    row.update({"zip_code_rural": float(zip_code == "rural"),
                "zip_code_surburban": float(zip_code == "suburban"),
                "zip_code_urban": float(zip_code == "urban")})
    row.update({f"channel_{c}": float(channel == c) for c in ("multichannel", "phone", "web")})
    return row
