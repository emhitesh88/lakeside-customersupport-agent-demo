"""Delete everything the demo created. Prints the list; deletes only with --yes.

Never touches the presenter's own model service `hitesh-haiku55`, the provider service
`anthropichitesh`, or the schema itself. The account-level budget is printed as a manual step.

Run: uv run python -m scripts.teardown          # dry run (list only)
     uv run python -m scripts.teardown --yes    # delete
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from lakeside.config import Config, load_config
from lakeside.dbx import CliError, cli

PROTECTED = ("hitesh-haiku55", "anthropichitesh")
SEASONAL_SECRET = Path(__file__).resolve().parent.parent / ".secrets" / "seasonal.json"
AGENT_APP = "agent-bricks-lakeside-support"
BRIDGE_APP = "lakeside-support-mcp"
TABLES = ("customers", "products", "orders", "order_items", "shipments", "returns", "store_credits",
          "policy_chunks", "lakeside_support_claude_payload", "lakeside_support_llm_payload")
FUNCTIONS = ("search_policies", "issue_store_credit", "mask_contact")
VOLUMES = ("raw", "policy_docs")
MEMORY_STORE = "lakeside-support-peboud-memory"
SESSION_STORE = "lakeside-support-peboud-sessions"
EXPERIMENT = "/Shared/agentbricks_traces/lakeside-support-peboud"
DASHBOARD = "Lakeside Agent Governance"


@dataclass(frozen=True)
class Item:
    kind: str
    name: str


def plan(cfg: Config) -> list[Item]:
    u = cfg.uc_name
    items = [
        Item("app", AGENT_APP), Item("app", BRIDGE_APP),
        Item("memory_store", MEMORY_STORE), Item("session_store", SESSION_STORE),
        Item("mcp_service", u("lakeside_support_agent")), Item("connection", u("lakeside_support_agent_conn")),
        Item("model_service", u("lakeside_support_claude")),
        Item("skill", u("refund_policy")),
        Item("genie_space", cfg.genie_space_id or "(none recorded)"),
        Item("dashboard", DASHBOARD), Item("experiment", EXPERIMENT),
        *[Item("function", u(f)) for f in FUNCTIONS],
        *[Item("table", u(t)) for t in TABLES],
        *[Item("volume", u(v)) for v in VOLUMES],
        Item("service_principal", cfg.sp_name),
        *[Item("group", g) for g in (cfg.care_group, cfg.seasonal_group, "lakeside_agent_runtime")],
        Item("budget", "Lakeside agents (account console: Usage > Budgets > delete)"),
    ]
    assert not any(p in i.name for i in items for p in PROTECTED), "protected resource in teardown plan"
    return items


def _agentbricks(*args: str, cfg: Config):
    env = {**os.environ, "AGENTBRICKS_DISABLE_AGENT_HINT": "1", "NO_COLOR": "1", "PYTHONIOENCODING": "utf-8"}
    res = subprocess.run(["agentbricks", "-p", cfg.profile, "-o", "json", *args],
                         capture_output=True, text=True, encoding="utf-8", env=env)
    if res.returncode != 0:
        raise CliError((res.stderr or res.stdout).strip())
    return json.loads(res.stdout) if res.stdout.strip().startswith(("{", "[")) else res.stdout


def _store_id(kind: str, name: str, cfg: Config) -> str | None:
    group = "memory" if kind == "memory_store" else "sessions"
    out = _agentbricks(group, "stores", "list", cfg=cfg)
    from scripts.reset import rows

    for r in rows(out):  # e.g. {"managed_memory_stores": [{"name": "memory-stores/<x>", "display_name": "<x>"}]}
        if name == r.get("display_name") or r.get("name", "").endswith(f"/{name}"):
            return r["name"]
    return None


def _principal_id(cfg: Config, kind: str, name: str) -> str | None:
    from gateway.identity import _items

    if kind == "group":
        rows = _items(cli("groups", "list", "--filter", f'displayName eq "{name}"', profile=cfg.profile), "Resources")
    else:
        rows = _items(cli("service-principals", "list", "--filter", f'displayName eq "{name}"', profile=cfg.profile),
                      "Resources")
    return rows[0]["id"] if rows else None


def run(item: Item, cfg: Config) -> None:
    p = cfg.profile
    k, n = item.kind, item.name
    if k == "app":
        cli("apps", "delete", n, profile=p)
    elif k in ("memory_store", "session_store"):
        sid = _store_id(k, n, cfg)
        if sid:
            _agentbricks("memory" if k == "memory_store" else "sessions", "stores", "delete", sid, cfg=cfg)
    elif k == "mcp_service":
        cli("ai-gateway", "delete-mcp-service", f"mcp-services/{n}", profile=p)
    elif k == "connection":
        cli("connections", "delete", n, profile=p)
    elif k == "model_service":
        cli("ai-gateway", "delete-model-service", f"model-services/{n}", profile=p)
    elif k == "skill":
        cli("ai-gateway", "delete-skill", f"skills/{n}", profile=p)
    elif k == "genie_space" and cfg.genie_space_id:
        cli("genie", "trash-space", cfg.genie_space_id, profile=p)
    elif k == "dashboard":
        from dashboards.deploy import find_existing

        listing = cli("lakeview", "list", profile=p)
        dash = find_existing(listing if isinstance(listing, list) else [])
        if dash:
            cli("lakeview", "trash", dash, profile=p)
    elif k == "experiment":
        exp = cli("experiments", "get-by-name", n, profile=p)
        cli("experiments", "delete-experiment", exp["experiment"]["experiment_id"], profile=p)
    elif k == "function":
        cli("functions", "delete", n, profile=p)
    elif k == "table":
        cli("tables", "delete", n, profile=p)
    elif k == "volume":
        cli("volumes", "delete", n, profile=p)
    elif k in ("service_principal", "group"):
        pid = _principal_id(cfg, k, n)
        if pid:
            cli("service-principals" if k == "service_principal" else "groups", "delete", pid, profile=p)
        if k == "service_principal":
            SEASONAL_SECRET.unlink(missing_ok=True)  # its OAuth secret is useless now
    elif k == "budget":
        print(f"  MANUAL: {n}")


def main(argv: list[str], runner=run, cfg: Config | None = None) -> int:
    cfg = cfg or load_config()
    items = plan(cfg)
    print("Teardown plan (protected, never deleted: " + ", ".join(PROTECTED) + ", and the schema):")
    for i in items:
        print(f"  {i.kind:<18} {i.name}")
    if "--yes" not in argv:
        print("Dry run. Re-run with --yes to delete.")
        return 0
    failed = 0
    for i in items:
        try:
            runner(i, cfg)
            print(f"deleted {i.kind} {i.name}")
        except CliError as e:
            if e.not_found:
                print(f"absent  {i.kind} {i.name}")
            else:
                failed += 1
                print(f"FAILED  {i.kind} {i.name}: {e}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
