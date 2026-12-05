"""Personas: account-level groups, the Seasonal Associate service principal, column masks and grants.

Workspace-local groups can't be Unity Catalog principals, so groups and the SP are created in the
account through the workspace-iam-v2 proxy commands.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from lakeside.config import Config, load_config, save_value
from lakeside.dbx import CliError, cli as _cli, sql as _sql

SECRETS_DIR = Path(__file__).resolve().parent.parent / ".secrets"


def cli(*args, cfg: Config | None = None, json_body=None):
    return _cli(*args, json_body=json_body, profile=(cfg.profile if cfg else "DEFAULT"))


def _items(resp, key: str) -> list[dict]:
    if isinstance(resp, list):
        return resp
    if isinstance(resp, dict):
        return resp.get(key, [])
    return []


def ensure_group(cfg: Config, name: str) -> str:
    found = _items(cli("workspace-iam-v2", "list-groups-proxy", "--filter", f'group_name eq "{name}"', cfg=cfg), "groups")
    for g in found:
        if g.get("group_name") == name:
            return str(g["group_id"])
    return str(cli("workspace-iam-v2", "create-group-proxy", "--group-name", name, cfg=cfg)["group_id"])


def ensure_member(cfg: Config, group_id: str, principal_id: str) -> None:
    try:
        cli("workspace-iam-v2", "get-direct-group-member-proxy", f"groups/{group_id}/direct-members/{principal_id}", cfg=cfg)
        return
    except CliError as e:
        if not (e.not_found or "not a direct member" in str(e)):
            raise
    cli("workspace-iam-v2", "create-direct-group-member-proxy", f"groups/{group_id}", principal_id, cfg=cfg)


def ensure_sp(cfg: Config) -> dict:
    """Return {'id', 'application_id'} for the Seasonal Associate SP, creating it in the account if needed."""
    rows = _items(cli("workspace-iam-v2", "list-service-principals-proxy", cfg=cfg), "service_principals")
    sp = next((r for r in rows if r.get("display_name") == cfg.sp_name), None)
    if sp is None:
        sp = cli("workspace-iam-v2", "create-service-principal-proxy", cfg.sp_name, "ACTIVE", cfg=cfg)
    return {"id": str(sp["service_principal_id"]), "application_id": sp["application_id"]}


def mask_sql(cfg: Config) -> list[str]:
    fn = cfg.fqn("mask_contact")
    return [
        f"CREATE OR REPLACE FUNCTION {fn}(v STRING) RETURNS STRING "
        f"RETURN CASE WHEN is_account_group_member('{cfg.care_group}') THEN v ELSE '***masked***' END",
        f"ALTER TABLE {cfg.fqn('customers')} ALTER COLUMN email SET MASK {fn}",
        f"ALTER TABLE {cfg.fqn('customers')} ALTER COLUMN phone SET MASK {fn}",
    ]


def grants_sql(cfg: Config) -> list[str]:
    schema = f"{cfg.catalog}.`{cfg.schema}`"
    out = []
    for g in (cfg.care_group, cfg.seasonal_group):
        out += [
            f"GRANT USE CATALOG ON CATALOG {cfg.catalog} TO `{g}`",
            f"GRANT USE SCHEMA ON SCHEMA {schema} TO `{g}`",
            f"GRANT SELECT ON SCHEMA {schema} TO `{g}`",
            f"GRANT READ VOLUME ON SCHEMA {schema} TO `{g}`",
        ]
    return out


def profile_block(name: str, host: str, client_id: str, secret: str) -> str:
    return f"[{name}]\nhost = {host}\nclient_id = {client_id}\nclient_secret = {secret}\n"


def upsert_profile(path: Path, name: str, host: str, client_id: str, secret: str) -> None:
    path = Path(path)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    text = re.sub(rf"(?ms)^\[{re.escape(name)}\]\n.*?(?=^\[|\Z)", "", text).rstrip() + "\n\n"
    path.write_text(text + profile_block(name, host, client_id, secret), encoding="utf-8")


def ensure_sp_profile(cfg: Config, sp: dict) -> None:
    """Create an OAuth secret once per SP and register CLI profile `lakeside-seasonal`."""
    SECRETS_DIR.mkdir(exist_ok=True)
    secret_file = SECRETS_DIR / "seasonal.json"
    stored = json.loads(secret_file.read_text()) if secret_file.exists() else {}
    if stored.get("client_id") == sp["application_id"]:
        secret = stored["secret"]
    else:  # none yet, or left over from an SP that teardown deleted
        secret = cli("service-principal-secrets-proxy", "create", sp["id"], cfg=cfg)["secret"]
        secret_file.write_text(json.dumps({"client_id": sp["application_id"], "secret": secret}))
    upsert_profile(Path.home() / ".databrickscfg", cfg.seasonal_profile, cfg.host, sp["application_id"], secret)


def ensure_identities(cfg: Config) -> str:
    care = ensure_group(cfg, cfg.care_group)
    seasonal = ensure_group(cfg, cfg.seasonal_group)
    me = cli("current-user", "me", cfg=cfg)["id"]
    ensure_member(cfg, care, str(me))
    sp = ensure_sp(cfg)
    ensure_member(cfg, seasonal, sp["id"])
    ensure_workspace_access(cfg, sp)
    save_value("sp_app_id", sp["application_id"])
    ensure_sp_profile(cfg, sp)
    for s in mask_sql(cfg) + grants_sql(cfg):
        _sql(s, profile=cfg.profile, warehouse_id=cfg.warehouse_id)
    return sp["application_id"]


def ensure_workspace_access(cfg: Config, sp: dict) -> None:
    """Assign the SP to this workspace and let it use the SQL warehouse."""
    try:
        cli("workspace-iam-v2", "create-workspace-assignment-proxy", cfg=cfg,
            json_body={"principal_id": sp["id"], "entitlements": ["WORKSPACE_ACCESS", "DATABRICKS_SQL_ACCESS"]})
    except CliError as e:
        if "already" not in str(e).lower() and "exist" not in str(e).lower():
            raise
    cli("permissions", "update", "warehouses", cfg.warehouse_id,
        json_body={"access_control_list": [{"service_principal_name": sp["application_id"], "permission_level": "CAN_USE"}]},
        cfg=cfg)


if __name__ == "__main__":
    print("seasonal SP app id:", ensure_identities(load_config()))
