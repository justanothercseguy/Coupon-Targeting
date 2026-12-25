"""SIMULATED randomized coupon campaigns with realistic customer signals.

No public dataset records browsing, carts, coupon history, discount size and timing
together with a random coupon assignment, so the demo store is simulated. Because we
write the simulator, the true effect of the coupon on every customer is known, which
also lets us check that the model recovers it. Everything trained on this is labelled
SIMULATED on the site and in the docs, and kept apart from the real-data results.

The rules below are assumptions chosen to be plausible, not facts about real shoppers:
  - recent cart abandoners, wishlisters and browsers who haven't bought: coupon helps most
  - loyal full-price buyers: buy anyway (sure things), a coupon mostly gives margin away
  - frequent discount hunters: buy anyway when there's a sale, small extra effect
  - people who ignore emails or return a lot: contact can put them off (sleeping dogs)
  - bigger discounts help, with diminishing returns; festivals raise everyone's baseline
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _sigmoid(z):
    return 1 / (1 + np.exp(-z))


def demo_store(n: int = 120_000, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    new = rng.random(n) < 0.25
    orders = np.where(new, 0, rng.poisson(4, n) + 1)
    days = np.where(new, np.nan, np.round(rng.exponential(60, n) + 1))
    aov = np.round(np.where(new, np.nan, rng.lognormal(3.6, 0.5, n)), 0)
    sessions = rng.poisson(np.where(new, 2, 5), n)
    cart = (rng.random(n) < np.where(sessions > 4, 0.35, 0.12)).astype(int)
    wish = rng.poisson(1.0, n)
    opens = np.where(rng.random(n) < 0.15, np.nan, np.round(rng.beta(2, 4, n), 2))  # no email on file
    received = np.where(new, 0, rng.poisson(3, n))
    redeemed = np.minimum(received, rng.binomial(received, rng.beta(2, 3, n)))
    full_price = np.where(new, np.nan, np.round(rng.beta(4, 2, n), 2))
    returns = np.where(new, np.nan, np.round(rng.beta(1, 9, n), 2))
    device = rng.choice(["mobile", "desktop", "app"], n, p=[0.55, 0.3, 0.15])
    source = rng.choice(["search", "social", "referral", "direct", "email"], n, p=[0.3, 0.25, 0.1, 0.2, 0.15])
    discount = rng.choice([5, 10, 15, 20, 30], n)
    margin = rng.choice([20, 30, 40, 50], n)
    period = rng.choice(["normal", "payday", "festival"], n, p=[0.65, 0.2, 0.15])

    # Baseline chance of buying in the next 14 days, without a coupon.
    redeem_rate = np.where(received > 0, redeemed / np.maximum(received, 1), 0.3)
    fp = np.nan_to_num(full_price, nan=0.5)
    z0 = (-3.0 + 0.25 * np.log1p(orders) * 2 - 0.006 * np.nan_to_num(days, nan=90)
          + 0.12 * sessions + 0.5 * cart + 0.1 * wish + 0.8 * fp * (orders > 3)
          + np.select([period == "festival", period == "payday"], [0.6, 0.3], 0.0)
          + np.where(device == "app", 0.3, 0.0))
    p0 = _sigmoid(z0)

    # True effect of the coupon on the log-odds scale (heterogeneous by design).
    disc = np.log1p(discount / 5) / np.log(7)                       # 5% -> 0.36 ... 30% -> 1.0
    lift = (0.15 + 0.9 * cart + 0.25 * np.minimum(wish, 4) / 4 + 0.5 * (orders == 0) * (sessions > 2)
            + 0.6 * redeem_rate * (1 - fp) - 0.6 * fp * (orders > 3)
            - 0.9 * (np.nan_to_num(opens, nan=0.3) < 0.1) - 1.2 * np.nan_to_num(returns, nan=0) * (orders > 0)
            - 0.2 * (period == "festival"))
    z1 = z0 + lift * disc * 0.9
    p1 = _sigmoid(z1)

    coupon = (rng.random(n) < 0.5).astype(int)                       # random assignment
    bought = (rng.random(n) < np.where(coupon == 1, p1, p0)).astype(int)
    return pd.DataFrame({
        "customer_id": np.arange(1, n + 1), "new_customer": np.where(new, "yes", "no"),
        "days_since_last_order": days, "orders_last_year": orders, "avg_order_value": aov,
        "sessions_last_30_days": sessions, "abandoned_cart": np.where(cart == 1, "yes", "no"),
        "wishlist_items": wish, "email_open_rate": opens, "coupons_received": received,
        "coupons_redeemed": redeemed, "full_price_share": full_price, "return_rate": returns,
        "device": device, "came_from": source, "discount_pct": discount, "margin_pct": margin,
        "season": period, "got_coupon": coupon, "bought": bought,
        "true_uplift": np.round(p1 - p0, 5)})


DEMO_FIELDS = {
    "new_customer": {"label": "New customer", "group": "essential", "help": "never bought before"},
    "days_since_last_order": {"label": "Days since last order", "group": "essential", "low": 1, "high": 365},
    "orders_last_year": {"label": "Orders in the last year", "group": "essential", "low": 0, "high": 20},
    "avg_order_value": {"label": "Average order value", "group": "essential", "low": 5, "high": 300},
    "sessions_last_30_days": {"label": "Site visits, last 30 days", "group": "activity", "low": 0, "high": 20},
    "abandoned_cart": {"label": "Left items in cart", "group": "activity"},
    "wishlist_items": {"label": "Wishlist items", "group": "activity", "low": 0, "high": 10},
    "email_open_rate": {"label": "Opens our emails", "group": "activity", "low": 0, "high": 1,
                        "help": "share of emails opened; blank if no email on file"},
    "coupons_received": {"label": "Coupons received before", "group": "activity", "low": 0, "high": 12},
    "coupons_redeemed": {"label": "Coupons used before", "group": "activity", "low": 0, "high": 12},
    "full_price_share": {"label": "Buys at full price", "group": "activity", "low": 0, "high": 1,
                         "help": "share of past orders without a discount"},
    "return_rate": {"label": "Returns", "group": "activity", "low": 0, "high": 1, "help": "share of orders returned"},
    "device": {"label": "Device", "group": "more"},
    "came_from": {"label": "Came from", "group": "more"},
    "discount_pct": {"label": "Discount", "group": "offer", "low": 5, "high": 30},
    "margin_pct": {"label": "Product margin", "group": "offer", "low": 10, "high": 60},
    "season": {"label": "Timing", "group": "offer"},
}

DEMO_PROFILES = [
    {"name": "Cart abandoner", "values": {"new_customer": "no", "days_since_last_order": 45, "orders_last_year": 3,
     "avg_order_value": 42, "sessions_last_30_days": 9, "abandoned_cart": "yes", "wishlist_items": 3,
     "email_open_rate": 0.4, "coupons_received": 3, "coupons_redeemed": 1, "full_price_share": 0.6,
     "return_rate": 0.05, "device": "mobile", "came_from": "social"}},
    {"name": "Loyal full-price buyer", "values": {"new_customer": "no", "days_since_last_order": 12, "orders_last_year": 11,
     "avg_order_value": 85, "sessions_last_30_days": 8, "abandoned_cart": "no", "wishlist_items": 1,
     "email_open_rate": 0.55, "coupons_received": 4, "coupons_redeemed": 0, "full_price_share": 0.95,
     "return_rate": 0.03, "device": "app", "came_from": "direct"}},
    {"name": "Discount hunter", "values": {"new_customer": "no", "days_since_last_order": 30, "orders_last_year": 7,
     "avg_order_value": 28, "sessions_last_30_days": 6, "abandoned_cart": "no", "wishlist_items": 2,
     "email_open_rate": 0.7, "coupons_received": 6, "coupons_redeemed": 6, "full_price_share": 0.1,
     "return_rate": 0.08, "device": "mobile", "came_from": "email"}},
    {"name": "Brand-new visitor", "values": {"new_customer": "yes", "sessions_last_30_days": 3, "abandoned_cart": "no",
     "wishlist_items": 1, "coupons_received": 0, "coupons_redeemed": 0, "device": "mobile", "came_from": "search"}},
    {"name": "Unhappy returner", "values": {"new_customer": "no", "days_since_last_order": 120, "orders_last_year": 4,
     "avg_order_value": 60, "sessions_last_30_days": 1, "abandoned_cart": "no", "wishlist_items": 0,
     "email_open_rate": 0.02, "coupons_received": 5, "coupons_redeemed": 0, "full_price_share": 0.7,
     "return_rate": 0.45, "device": "desktop", "came_from": "direct"}},
]


def sample_campaign(n: int = 20_000, seed: int = 7) -> pd.DataFrame:
    """A smaller SIMULATED shop with its own column names, used as the example file for
    'Add a shop' on the site. Coupons were given out at random to about 40%."""
    rng = np.random.default_rng(seed)
    months = rng.integers(0, 60, n)
    orders = rng.poisson(2 + months / 12, n)
    basket = np.round(rng.lognormal(3.2, 0.4, n), 2)
    visits = rng.poisson(3, n)
    cart = rng.random(n) < 0.2
    opens = np.round(rng.beta(2, 5, n) * 100)
    region = rng.choice(["North", "South", "East", "West"], n)
    member = rng.random(n) < 0.3
    z0 = -2.6 + 0.15 * np.log1p(orders) * 3 + 0.1 * visits + 0.6 * cart + 0.4 * member
    lift = 0.1 + 0.5 * cart + 0.25 * (orders <= 1) - 0.3 * member - 0.4 * (opens < 5)
    coupon = rng.random(n) < 0.4
    p = _sigmoid(z0 + np.where(coupon, lift, 0))
    bought = rng.random(n) < p
    return pd.DataFrame({
        "Customer ID": [f"C{100000 + i}" for i in range(n)], "Months as customer": months,
        "Orders last year": orders, "Basket value": basket, "Visits last month": visits,
        "Abandoned cart": np.where(cart, "Yes", "No"), "Newsletter opens %": opens, "Region": region,
        "Loyalty member": np.where(member, "Yes", "No"),
        "Coupon sent": np.where(coupon, "Yes", "No"), "Bought": np.where(bought, "Yes", "No")})
