"""Agent over MCP: bridge app + Unity Gateway MCP service `lakeside_support_agent`.

    Claude Code ──► Unity Gateway MCP service lakeside_support_agent (EXECUTE: Care Leads)
                     └─► UC HTTP connection lakeside_support_agent_conn (OAuth M2M)
                          └─► Databricks App lakeside-support-mcp (/mcp, FastMCP)
                               └─► agent app /api/invocations (as the bridge app's SP)

The bridge app's service principal is added to the Seasonal Associates group: callers from outside
the chat UI get least privilege (masked contact data, no store-credit tool).

Run: uv run python -m gateway.mcp_service
"""
from __future__ import annotations

import json
from pathlib import Path

from gateway.identity import _items, ensure_group, ensure_member
from lakeside.config import Config, load_config
from lakeside.dbx import CliError, cli as _cli

ROOT = Path(__file__).resolve().parent.parent
BRIDGE_APP = "lakeside-support-mcp"
AGENT_APP = "agent-bricks-lakeside-support"
CONNECTION = "lakeside_support_agent_conn"
SERVICE = "lakeside_support_agent"
TOOL = "ask_lakeside_support"
SEASONAL_SECRET = ROOT / ".secrets" / "seasonal.json"


def cli(*args, cfg: Config, json_body=None):
    return _cli(*args, json_body=json_body, profile=cfg.profile)


def bridge_source_path(cfg: Config) -> str:
    return f"/Workspace/Users/{cfg.user_email}/{BRIDGE_APP}"


def connection_body(cfg: Config, bridge_url: str, client_id: str, client_secret: str) -> dict:
    return {
        "name": CONNECTION,
        "connection_type": "HTTP",
        "comment": "Unity Gateway -> lakeside-support MCP bridge app",
        "options": {
            "host": bridge_url.rstrip("/"),
            "base_path": "/mcp",
            "client_id": client_id,
            "client_secret": client_secret,
            "oauth_scope": "all-apis",
            "token_endpoint": f"{cfg.host.rstrip('/')}/oidc/v1/token",
        },
    }


def mcp_service_body(cfg: Config) -> dict:
    return {"comment": "lakeside-support agent as an MCP tool",
            "config": {"source_connection": {"name": f"connections/{cfg.uc_name(CONNECTION)}"},
                       "include_tool_selectors": [TOOL]}}


def gateway_mcp_url(cfg: Config) -> str:
    return f"{cfg.host.rstrip('/')}/ai-gateway/mcp-services/{cfg.uc_name(SERVICE)}"


def grant_execute(cfg: Config) -> None:
    cli("grants", "update", "mcp_service", cfg.uc_name(SERVICE), cfg=cfg,
        json_body={"changes": [{"principal": cfg.care_group, "add": ["EXECUTE"]}]})


def _sp_scim_id(cfg: Config, application_id: str) -> str:
    rows = _items(_cli("workspace-iam-v2", "list-service-principals-proxy", profile=cfg.profile), "service_principals")
    return str(next(r for r in rows if r.get("application_id") == application_id)["service_principal_id"])


def ensure_bridge_app(cfg: Config) -> None:
    """Create the bridge app if it is missing (e.g. after teardown); deploy needs it to exist."""
    try:
        cli("apps", "get", BRIDGE_APP, cfg=cfg)
    except CliError as e:
        if not (e.not_found or "does not exist" in str(e)):
            raise
        cli("apps", "create", BRIDGE_APP, cfg=cfg)


def deploy_bridge(cfg: Config) -> dict:
    ensure_bridge_app(cfg)
    path = bridge_source_path(cfg)
    _cli("workspace", "import-dir", str(ROOT / "mcp_bridge"), path, "--overwrite", profile=cfg.profile, output_json=False)
    cli("apps", "deploy", BRIDGE_APP, "--source-code-path", path, cfg=cfg)
    return cli("apps", "get", BRIDGE_APP, cfg=cfg)


def grant_bridge_identity(cfg: Config, bridge: dict) -> None:
    """Bridge SP -> Seasonal group (least privilege) + CAN_USE on the agent; Seasonal group -> CAN_USE on bridge."""
    sp_client = bridge["service_principal_client_id"]
    ensure_member(cfg, ensure_group(cfg, cfg.seasonal_group), _sp_scim_id(cfg, sp_client))
    cli("apps", "update-permissions", AGENT_APP, cfg=cfg, json_body={"access_control_list": [
        {"service_principal_name": sp_client, "permission_level": "CAN_USE"}]})
    cli("apps", "update-permissions", BRIDGE_APP, cfg=cfg, json_body={"access_control_list": [
        {"group_name": cfg.seasonal_group, "permission_level": "CAN_USE"},
        {"group_name": cfg.care_group, "permission_level": "CAN_USE"}]})


def ensure_connection(cfg: Config, bridge_url: str) -> None:
    secret = json.loads(SEASONAL_SECRET.read_text(encoding="utf-8"))
    body = connection_body(cfg, bridge_url, secret["client_id"], secret["secret"])
    try:
        existing = cli("connections", "get", cfg.uc_name(CONNECTION), cfg=cfg)
        if (existing.get("options") or {}).get("client_id") != secret["client_id"]:
            # The Seasonal SP was recreated: point the connection at its new credentials.
            cli("connections", "update", cfg.uc_name(CONNECTION), cfg=cfg,
                json_body={"options": body["options"]})
    except CliError as e:
        if not e.not_found:
            raise
        # Schema-level connection: bare name + --parent; addressed as catalog.schema.name afterwards.
        cli("connections", "create", "--parent", cfg.schema_resource, cfg=cfg, json_body=body)


def ensure_mcp_service(cfg: Config) -> None:
    try:
        cli("ai-gateway", "get-mcp-service", f"mcp-services/{cfg.uc_name(SERVICE)}", cfg=cfg)
    except CliError as e:
        if not e.not_found:
            raise
        cli("ai-gateway", "create-mcp-service", cfg.schema_resource, SERVICE, cfg=cfg, json_body=mcp_service_body(cfg))
    grant_execute(cfg)


if __name__ == "__main__":
    cfg = load_config()
    bridge = deploy_bridge(cfg)
    grant_bridge_identity(cfg, bridge)
    ensure_connection(cfg, bridge["url"])
    ensure_mcp_service(cfg)
    print(f"MCP ready: {gateway_mcp_url(cfg)}")
