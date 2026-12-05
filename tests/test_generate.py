import pandas as pd
import pytest

from data.generate import HERO_DAMAGED_ORDER, HERO_DELAYED_ORDER, generate


@pytest.fixture(scope="module")
def frames():
    return generate(seed=42)


def test_tables_present(frames):
    assert set(frames) == {"customers", "products", "orders", "order_items", "shipments", "returns", "store_credits"}


def test_tiers_only_standard_premium(frames):
    assert set(frames["customers"]["tier"]) == {"STANDARD", "PREMIUM"}


def _order(frames, oid):
    o = frames["orders"].set_index("order_id").loc[oid]
    c = frames["customers"].set_index("customer_id").loc[o["customer_id"]]
    s = frames["shipments"].set_index("order_id").loc[oid]
    return o, c, s


def test_hero_10423(frames):
    o, c, s = _order(frames, HERO_DAMAGED_ORDER)
    assert HERO_DAMAGED_ORDER == 10423
    assert c["full_name"] == "Jordan Ellis"
    assert c["tier"] == "PREMIUM"
    assert pd.isna(c["preferred_remedy"])
    assert s["status"] == "DELIVERED_DAMAGED"
    items = frames["order_items"][frames["order_items"]["order_id"] == HERO_DAMAGED_ORDER]
    prods = frames["products"].set_index("product_id").loc[items["product_id"]]
    assert "Tents" in set(prods["category"])


def test_hero_10587_delayed(frames):
    o, c, s = _order(frames, HERO_DELAYED_ORDER)
    assert c["tier"] == "STANDARD"
    assert s["status"] in {"IN_TRANSIT", "DELIVERED"}
    late = (pd.Timestamp(s["actual_delivery"]) if pd.notna(s["actual_delivery"]) else pd.Timestamp("2026-12-05")) - pd.Timestamp(s["promised_delivery"])
    assert late.days >= 6


def test_sizes(frames):
    assert 1900 <= len(frames["customers"]) <= 2100
    assert 140 <= len(frames["products"]) <= 160
    assert 19000 <= len(frames["orders"]) <= 21000
    assert len(frames["shipments"]) == len(frames["orders"])


def test_deterministic():
    a, b = generate(seed=7), generate(seed=7)
    for k in a:
        pd.testing.assert_frame_equal(a[k], b[k])


def test_fk_integrity(frames):
    assert frames["orders"]["customer_id"].isin(frames["customers"]["customer_id"]).all()
    assert frames["order_items"]["product_id"].isin(frames["products"]["product_id"]).all()
    assert frames["order_items"]["order_id"].isin(frames["orders"]["order_id"]).all()


def test_pii_is_safe_fake(frames):
    assert frames["customers"]["email"].str.endswith(("@example.com", "@example.net", "@example.org")).all()
    assert frames["customers"]["phone"].str.startswith("+1-555-").all()


def test_some_delayed_and_damaged(frames):
    st = frames["shipments"]["status"].value_counts()
    assert st.get("DELIVERED_DAMAGED", 0) >= 50
    assert st.get("IN_TRANSIT", 0) >= 50
