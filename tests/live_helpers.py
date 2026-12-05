"""Helpers for tests marked `live` (they talk to the real workspace)."""
from lakeside.config import load_config
from lakeside.dbx import sql


def q(statement: str, profile: str | None = None) -> list[dict]:
    cfg = load_config()
    return sql(statement, profile=profile or cfg.profile, warehouse_id=cfg.warehouse_id)
