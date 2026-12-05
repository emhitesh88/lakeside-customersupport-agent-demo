"""Genie space "Lakeside Orders" over the synthetic retail tables.

Run: uv run python -m gateway.genie
"""
from __future__ import annotations

import hashlib
import json

from lakeside.config import Config, load_config, save_value
from lakeside.dbx import cli as _cli

TITLE = "Lakeside Orders"
TABLES = ("customers", "orders", "order_items", "products", "shipments", "returns", "store_credits")

INSTRUCTIONS = """\
# Lakeside Orders

Order, shipment, return and customer data for Lakeside Outfitters (fictional outdoor-gear retailer).

## Entities
- customers (customer_id, full_name, email, phone, tier, preferred_remedy). tier is STANDARD or PREMIUM.
- orders (order_id, customer_id, order_date, channel, order_total) joins customers on customer_id.
- order_items (order_id, line_no, product_id, quantity, unit_price) joins products on product_id.
- shipments (order_id, carrier, tracking_no, status, promised_delivery, actual_delivery). One row per order.
  status is DELIVERED, DELIVERED_DAMAGED or IN_TRANSIT.
- returns and store_credits record historical returns and credits.

## Business rules
- An order is late when actual_delivery > promised_delivery, or when it is still IN_TRANSIT after promised_delivery (use current_date()).
- Days late = datediff(coalesce(actual_delivery, current_date()), promised_delivery).
- Email and phone may be masked for some users; never try to unmask them.
- Always answer with the order_id and use fully qualified table names.
"""


def cli(*args, cfg: Config, json_body=None):
    return _cli(*args, json_body=json_body, profile=cfg.profile)


def grant_run(cfg: Config, space_id: str) -> None:
    acl = [{"group_name": g, "permission_level": "CAN_RUN"} for g in (cfg.care_group, cfg.seasonal_group)]
    cli("permissions", "update", "genie", space_id, cfg=cfg, json_body={"access_control_list": acl})


def build_serialized_space(cfg: Config) -> dict:
    return {
        "version": 2,
        "data_sources": {"tables": [{"identifier": cfg.uc_name(t)} for t in sorted(TABLES)]},
        "instructions": {"text_instructions": [{
            "id": hashlib.md5(TITLE.encode()).hexdigest(),
            "content": [line + "\n" for line in INSTRUCTIONS.splitlines()],
        }]},
    }


def _spaces(resp) -> list[dict]:
    return resp.get("spaces", []) if isinstance(resp, dict) else (resp or [])


def ensure_genie_space(cfg: Config) -> str:
    for s in _spaces(cli("genie", "list-spaces", cfg=cfg)):
        if s.get("title") == TITLE:
            save_value("genie_space_id", s["space_id"])
            grant_run(cfg, s["space_id"])
            return s["space_id"]
    created = cli("genie", "create-space", cfg.warehouse_id, json.dumps(build_serialized_space(cfg)),
                  "--title", TITLE, "--description", "Lakeside Outfitters orders, shipments and customers", cfg=cfg)
    save_value("genie_space_id", created["space_id"])
    grant_run(cfg, created["space_id"])
    return created["space_id"]


if __name__ == "__main__":
    print(ensure_genie_space(load_config()))
