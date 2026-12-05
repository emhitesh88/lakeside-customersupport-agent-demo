"""Agent tools as Unity Catalog functions, exposed through the managed UC-functions MCP server.

- search_policies(query): top-3 policy snippets (both personas)
- issue_store_credit(order_id, amount, reason): the governed action (Care Leads only)

Run: uv run python -m gateway.tools
"""
from __future__ import annotations

from lakeside.config import Config, load_config
from lakeside.dbx import cli as _cli, sql as _sql


def cli(*args, cfg: Config, json_body=None):
    return _cli(*args, json_body=json_body, profile=cfg.profile)


def search_policies_sql(cfg: Config) -> str:
    return f"""CREATE OR REPLACE FUNCTION {cfg.fqn('search_policies')}(
  query STRING COMMENT 'Keywords describing the customer situation, e.g. damaged tent refund'
)
RETURNS TABLE (doc STRING, text STRING)
COMMENT 'Search Lakeside Outfitters policy documents (returns, shipping delays, warranty, premium membership, store credit). Returns the 3 most relevant policy sentences with the document name to cite.'
RETURN
  SELECT doc, text FROM {cfg.fqn('policy_chunks')}
  ORDER BY aggregate(filter(split(lower(query), '[^a-z0-9%$]+'), w -> length(w) > 2), 0,
                     (acc, w) -> acc + IF(instr(lower(text), w) > 0, 1, 0)) DESC, doc, chunk_id
  LIMIT 3"""


def issue_store_credit_sql(cfg: Config) -> str:
    return f"""CREATE OR REPLACE FUNCTION {cfg.fqn('issue_store_credit')}(
  order_id BIGINT COMMENT 'Order the credit is for',
  amount DOUBLE COMMENT 'Store credit amount in USD',
  reason STRING COMMENT 'Short reason, e.g. damaged on arrival'
)
RETURNS STRING
COMMENT 'Issue store credit to the customer of an order. Only Customer Care Leads may call this. Credits above $150 need approval.'
RETURN concat('Store credit SC-', cast(order_id AS STRING), '-', cast(cast(round(amount * 100) AS INT) AS STRING),
              ' issued: $', format_number(amount, 2), ' for order ', cast(order_id AS STRING), ' (', reason, ').')"""


def grant_functions(cfg: Config) -> None:
    both = [cfg.care_group, cfg.seasonal_group]
    for fn, principals in (("search_policies", both), ("issue_store_credit", [cfg.care_group])):
        cli("grants", "update", "function", cfg.uc_name(fn), cfg=cfg,
            json_body={"changes": [{"principal": p, "add": ["EXECUTE"]} for p in principals]})


def functions_mcp_url(cfg: Config) -> str:
    return f"{cfg.host.rstrip('/')}/api/2.0/mcp/functions/{cfg.catalog}/{cfg.schema}"


def ensure_tools(cfg: Config) -> None:
    for stmt in (search_policies_sql(cfg), issue_store_credit_sql(cfg)):
        _sql(stmt, profile=cfg.profile, warehouse_id=cfg.warehouse_id)
    grant_functions(cfg)


if __name__ == "__main__":
    ensure_tools(load_config())
    print("tools ready")
