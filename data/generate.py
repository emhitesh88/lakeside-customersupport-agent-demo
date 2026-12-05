"""Deterministic synthetic data for Lakeside Outfitters (fictional retailer)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from faker import Faker

HERO_DAMAGED_ORDER = 10423
HERO_DELAYED_ORDER = 10587
HERO_CUSTOMER_ID = 1001
HERO_DELAYED_CUSTOMER_ID = 1002
HERO_TENT_PRODUCT_ID = 501
TODAY = pd.Timestamp("2026-12-05")

CATEGORIES = {
    "Tents": (149, 699), "Backpacks": (59, 299), "Sleeping Bags": (49, 349),
    "Footwear": (79, 249), "Apparel": (25, 199), "Cooking": (15, 149), "Accessories": (9, 89),
}
CARRIERS = ["NorthPost", "Swift Parcel", "TrailFreight"]
EMAIL_DOMAINS = ["example.com", "example.net", "example.org"]


def _products(rng: np.random.Generator, fake: Faker) -> pd.DataFrame:
    pid = HERO_TENT_PRODUCT_ID
    rows = [dict(product_id=pid, name="Summit Ridge 4-Person Tent", category="Tents", price=449.0, warranty_months=24)]
    cats = list(CATEGORIES)
    for i in range(149):
        pid += 1
        cat = cats[i % len(cats)]
        lo, hi = CATEGORIES[cat]
        rows.append(dict(
            product_id=pid,
            name=f"{fake.color_name()} {fake.word().title()} {cat}",
            category=cat,
            price=float(round(rng.uniform(lo, hi), 2)),
            warranty_months=24 if cat in ("Tents", "Backpacks", "Sleeping Bags") else 12,
        ))
    return pd.DataFrame(rows)


def _customers(rng: np.random.Generator, fake: Faker, n: int = 2000) -> pd.DataFrame:
    rows = []
    for i in range(n):
        cid = HERO_CUSTOMER_ID + i
        name = fake.name()
        tier = "PREMIUM" if rng.random() < 0.2 else "STANDARD"
        pref = [None, "REFUND", "STORE_CREDIT"][int(rng.choice(3, p=[0.4, 0.3, 0.3]))]
        if cid == HERO_CUSTOMER_ID:
            name, tier, pref = "Jordan Ellis", "PREMIUM", None
        elif cid == HERO_DELAYED_CUSTOMER_ID:
            tier = "STANDARD"
        user = "".join(ch for ch in name.lower().replace(" ", ".") if ch.isalnum() or ch == ".")
        rows.append(dict(
            customer_id=cid, full_name=name,
            email=f"{user}{i}@{EMAIL_DOMAINS[i % 3]}",
            phone=f"+1-555-{int(rng.integers(100, 1000)):03d}-{int(rng.integers(1000, 10000)):04d}",
            tier=tier, preferred_remedy=pref, city=fake.city(),
            joined_date=(TODAY - pd.Timedelta(days=int(rng.integers(30, 2000)))).date(),
        ))
    return pd.DataFrame(rows)


def _shipments(rng, orders: pd.DataFrame) -> pd.DataFrame:
    n = len(orders)
    od = pd.to_datetime(orders["order_date"])
    promised = od + pd.to_timedelta(5, unit="D")
    delay = rng.choice([0, 0, 0, 1, 2, 4, 7, 10], size=n)
    actual = promised + pd.to_timedelta(delay, unit="D")
    status = np.where(actual <= TODAY, "DELIVERED", "IN_TRANSIT")
    damaged = rng.random(n) < 0.02
    status = np.where(damaged & (status == "DELIVERED"), "DELIVERED_DAMAGED", status)
    actual = actual.where(status != "IN_TRANSIT", pd.NaT)
    s = pd.DataFrame({
        "order_id": orders["order_id"].to_numpy(),
        "carrier": rng.choice(CARRIERS, size=n),
        "tracking_no": [f"LK{oid}{int(rng.integers(100, 1000))}" for oid in orders["order_id"]],
        "status": status,
        "promised_delivery": promised.dt.date,
        "actual_delivery": actual.dt.date,
    }).set_index("order_id")
    s.loc[HERO_DAMAGED_ORDER, ["status", "promised_delivery", "actual_delivery"]] = [
        "DELIVERED_DAMAGED", pd.Timestamp("2026-11-25").date(), pd.Timestamp("2026-11-26").date()]
    s.loc[HERO_DELAYED_ORDER, ["status", "promised_delivery", "actual_delivery"]] = [
        "IN_TRANSIT", pd.Timestamp("2026-11-23").date(), None]
    return s.reset_index()


def generate(seed: int = 42) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    Faker.seed(seed)
    fake = Faker()

    products = _products(rng, fake)
    customers = _customers(rng, fake)

    n_orders = 20000
    order_ids = np.arange(10001, 10001 + n_orders)
    cust_ids = rng.choice(customers["customer_id"].to_numpy(), size=n_orders)
    days_ago = rng.integers(1, 365, size=n_orders)
    cust_ids[HERO_DAMAGED_ORDER - 10001] = HERO_CUSTOMER_ID
    cust_ids[HERO_DELAYED_ORDER - 10001] = HERO_DELAYED_CUSTOMER_ID
    days_ago[HERO_DAMAGED_ORDER - 10001] = (TODAY - pd.Timestamp("2026-11-20")).days
    days_ago[HERO_DELAYED_ORDER - 10001] = (TODAY - pd.Timestamp("2026-11-18")).days
    orders = pd.DataFrame({
        "order_id": order_ids,
        "customer_id": cust_ids,
        "order_date": (TODAY - pd.to_timedelta(days_ago, unit="D")).date,
        "channel": rng.choice(["web", "app", "store"], size=n_orders, p=[0.6, 0.3, 0.1]),
    })

    n_items = rng.integers(1, 4, size=n_orders)
    item_order = np.repeat(order_ids, n_items)
    item_prod = rng.choice(products["product_id"].to_numpy(), size=len(item_order))
    item_prod[int(np.argmax(item_order == HERO_DAMAGED_ORDER))] = HERO_TENT_PRODUCT_ID
    order_items = pd.DataFrame({
        "order_id": item_order,
        "line_no": np.concatenate([np.arange(1, k + 1) for k in n_items]),
        "product_id": item_prod,
        "quantity": rng.integers(1, 3, size=len(item_order)),
    })
    order_items["unit_price"] = order_items["product_id"].map(products.set_index("product_id")["price"]).to_numpy()
    totals = (order_items["quantity"] * order_items["unit_price"]).groupby(order_items["order_id"]).sum()
    orders["order_total"] = orders["order_id"].map(totals).round(2).to_numpy()

    shipments = _shipments(rng, orders)

    dmg = shipments[(shipments["status"] == "DELIVERED_DAMAGED") & (shipments["order_id"] != HERO_DAMAGED_ORDER)]
    returns = pd.DataFrame({
        "return_id": np.arange(1, len(dmg) + 1),
        "order_id": dmg["order_id"].to_numpy(),
        "reason": "DAMAGED",
        "status": rng.choice(["OPEN", "RESOLVED"], size=len(dmg)),
    })
    resolved = returns[returns["status"] == "RESOLVED"]
    store_credits = pd.DataFrame({
        "credit_ref": [f"SC-{o}-H" for o in resolved["order_id"]],
        "order_id": resolved["order_id"].to_numpy(),
        "amount": orders.set_index("order_id").loc[resolved["order_id"], "order_total"].round(2).to_numpy(),
        "reason": "Damaged on arrival",
        "issued_by": "historical",
    })

    return dict(customers=customers, products=products, orders=orders, order_items=order_items,
                shipments=shipments, returns=returns, store_credits=store_credits)
