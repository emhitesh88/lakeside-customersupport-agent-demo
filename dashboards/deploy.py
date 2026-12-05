"""Deploy the AI/BI dashboard "Lakeside Agent Governance" and publish it.

The committed template holds placeholders, never workspace IDs. At deploy time they are filled in
from config.local.toml and live lookups (the app service principals), so the public repo stays clean.

Run: uv run python -m dashboards.deploy
"""
from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path

from lakeside.config import Config, load_config
from lakeside.dbx import CliError, cli

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "lakeside_governance.lvdash.json"
DISPLAY_NAME = "Lakeside Agent Governance"
SEASONAL_SECRET = HERE.parent / ".secrets" / "seasonal.json"
AGENT_APP = "agent-bricks-lakeside-support"
BRIDGE_APP = "lakeside-support-mcp"
_PLACEHOLDER = re.compile(r"\{\{([A-Z_]+)\}\}")


def render(template: str, cfg: Config, ids: dict[str, str]) -> str:
    values = {"CATALOG": cfg.catalog, "SCHEMA": cfg.schema, **ids}
    return _PLACEHOLDER.sub(lambda m: values[m.group(1)], template)


def find_existing(listing: list[dict]) -> str | None:
    for d in listing:
        if d.get("display_name") == DISPLAY_NAME and d.get("lifecycle_state", "ACTIVE") == "ACTIVE":
            return d["dashboard_id"]
    return None


def _app_sp(cfg: Config, app: str) -> str:
    try:
        return cli("apps", "get", app, profile=cfg.profile)["service_principal_client_id"]
    except CliError as e:
        if e.not_found:
            return "none"
        raise


def lookup_ids(cfg: Config) -> dict[str, str]:
    seasonal = json.loads(SEASONAL_SECRET.read_text(encoding="utf-8"))["client_id"]
    return {"AGENT_SP": _app_sp(cfg, AGENT_APP), "SEASONAL_SP": seasonal, "BRIDGE_SP": _app_sp(cfg, BRIDGE_APP)}


def _call_with_body(cfg: Config, args: list[str], body: dict) -> dict:
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(body, f)
        path = f.name
    try:
        return cli(*args, "--json", f"@{path}", profile=cfg.profile)
    finally:
        Path(path).unlink(missing_ok=True)


def deploy(cfg: Config) -> str:
    serialized = render(TEMPLATE.read_text(encoding="utf-8"), cfg, lookup_ids(cfg))
    listing = cli("lakeview", "list", profile=cfg.profile)
    listing = listing if isinstance(listing, list) else (listing or {}).get("dashboards", [])
    dash_id = find_existing(listing)
    body = {"display_name": DISPLAY_NAME, "warehouse_id": cfg.warehouse_id, "serialized_dashboard": serialized}
    if dash_id:
        _call_with_body(cfg, ["lakeview", "update", dash_id], body)
    else:
        folder = f"/Workspace/Users/{cfg.user_email}/lakeside"
        cli("workspace", "mkdirs", folder, profile=cfg.profile, output_json=False)
        dash_id = _call_with_body(cfg, ["lakeview", "create"], {**body, "parent_path": folder})["dashboard_id"]
    cli("lakeview", "publish", dash_id, "--warehouse-id", cfg.warehouse_id, profile=cfg.profile)
    return dash_id


if __name__ == "__main__":
    cfg = load_config()
    dash_id = deploy(cfg)
    print(f"Published: {cfg.host.rstrip('/')}/dashboardsv3/{dash_id}/published")
