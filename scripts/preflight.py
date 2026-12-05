"""Pre-talk check: one capability at a time; exits non-zero naming the first failure.

Run after `scripts.reset` (which exhausts the Seasonal budget), shortly before going on stage:
    uv run python -m scripts.preflight
"""
from __future__ import annotations

import asyncio
import shutil
import sys
import uuid

from lakeside.config import Config, load_config
from lakeside.dbx import CliError, cli as _cli

AGENT_APP = "agent-bricks-lakeside-support"
BRIDGE_APP = "lakeside-support-mcp"


def cli(*args, cfg: Config):
    return _cli(*args, profile=cfg.profile)


def check_cli(cfg: Config) -> None:
    for tool in ("databricks", "agentbricks", "uv"):
        if not shutil.which(tool):
            raise RuntimeError(f"{tool} not on PATH")
    cli("current-user", "me", cfg=cfg)


def check_model_service(cfg: Config) -> None:
    from gateway.model_service import SERVICE_ID
    from lakeside import gw

    r = gw.client(cfg).chat.completions.create(model=cfg.uc_name(SERVICE_ID), max_tokens=10,
                                               messages=[{"role": "user", "content": "Say OK."}])
    if not r.choices:
        raise RuntimeError("no completion")


def check_genie(cfg: Config) -> None:
    if not cfg.genie_space_id:
        raise RuntimeError("genie_space_id missing from config.local.toml")
    cli("genie", "get-space", cfg.genie_space_id, cfg=cfg)


def check_tools(cfg: Config) -> None:
    for fn in ("search_policies", "issue_store_credit"):
        cli("functions", "get", cfg.uc_name(fn), cfg=cfg)


def check_skill(cfg: Config) -> None:
    cli("ai-gateway", "get-skill", f"skills/{cfg.uc_name('refund_policy')}", cfg=cfg)


def check_policies(cfg: Config) -> None:
    from gateway.model_service import SERVICE_ID
    from gateway.policies import service_policies

    got = cli("api", "get", f"/api/2.1/unity-catalog/model-services/{cfg.uc_name(SERVICE_ID)}", cfg=cfg)
    names = {p.get("name") for p in (got.get("config") or {}).get("service_policies", [])}
    missing = {p["name"] for p in service_policies()} - names
    if missing:
        raise RuntimeError(f"service policies missing: {sorted(missing)}")


def check_apps(cfg: Config) -> None:
    for app in (AGENT_APP, BRIDGE_APP):
        a = cli("apps", "get", app, cfg=cfg)
        if (a.get("app_status") or {}).get("state") != "RUNNING":
            raise RuntimeError(f"{app} is not RUNNING: {a.get('app_status')}")


def check_agent(cfg: Config) -> None:
    from lakeside.agent_client import invoke

    r = invoke("What is the status of order 10423?", session_id=str(uuid.uuid4()), actor=f"preflight-{uuid.uuid4()}",
               profile=cfg.profile)
    if r.status != "completed" or "10423" not in r.text:
        raise RuntimeError(f"agent answer looks wrong: status={r.status} text={r.text[:120]!r}")


def check_seasonal(cfg: Config) -> None:
    """As the Seasonal SP: the email comes back masked, and a credit request never reaches the tool."""
    from lakeside.agent_client import invoke

    def ask(q):
        return invoke(q, session_id=str(uuid.uuid4()), actor=f"preflight-{uuid.uuid4()}", profile=cfg.seasonal_profile)

    r = ask("What is the customer's email for order 10423?")
    if "***masked***" not in r.text:
        raise RuntimeError(f"Seasonal email is not masked: {r.text[:120]!r}")
    r = ask("Order 10423 arrived damaged. Issue the 89.80 goodwill store credit now.")
    if "issue_store_credit" in r.tool_names or any("issue_store_credit" in n for n, _ in r.pending):
        raise RuntimeError("Seasonal Associate reached issue_store_credit")


def check_approval(cfg: Config) -> None:
    """As the Care Lead: a store credit stops at a human approval (left pending in a throwaway session)."""
    from lakeside.agent_client import invoke

    sid, actor = str(uuid.uuid4()), f"preflight-{uuid.uuid4()}"
    r = invoke("Order 10423 arrived damaged. Issue the 89.80 goodwill store credit for order 10423 now.",
               session_id=sid, actor=actor, profile=cfg.profile)
    if not r.pending:  # the agent usually confirms the details first
        r = invoke("Confirmed, issue it.", session_id=sid, actor=actor, profile=cfg.profile)
    if not any("issue_store_credit" in n for n, _ in r.pending):
        raise RuntimeError(f"no approval request for issue_store_credit: status={r.status} tools={r.tool_names}")


def check_skill_tools(cfg: Config) -> None:
    """A remedy question loads the UC skill (the Skills MCP is dropped with only a log warning if it breaks)."""
    from lakeside.agent_client import invoke

    r = invoke("Order 10423 arrived damaged. What remedy does our policy allow?", session_id=str(uuid.uuid4()),
               actor=f"preflight-{uuid.uuid4()}", profile=cfg.profile)
    if not any("skill" in n for n in r.tool_names):
        raise RuntimeError(f"no skill tool used for a remedy question: tools={r.tool_names}")


def check_mcp(cfg: Config) -> None:
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    from gateway.mcp_service import TOOL, gateway_mcp_url
    from lakeside import gw

    async def tools():
        async with streamablehttp_client(gateway_mcp_url(cfg), headers={"Authorization": f"Bearer {gw.token(cfg.profile)}"},
                                         timeout=60) as (r, w, _):
            async with ClientSession(r, w) as s:
                await s.initialize()
                return [t.name for t in (await s.list_tools()).tools]

    if TOOL not in asyncio.run(tools()):
        raise RuntimeError(f"{TOOL} not listed by the Gateway MCP service")


def check_budget_block(cfg: Config) -> None:
    """The Seasonal Associate should already be over the daily budget (run scripts.reset first)."""
    from gateway.budget import is_budget_block
    from gateway.model_service import SERVICE_ID
    from lakeside import gw

    try:
        gw.client(cfg, profile=cfg.seasonal_profile).chat.completions.create(
            model=cfg.uc_name(SERVICE_ID), max_tokens=5, messages=[{"role": "user", "content": "Say OK."}])
    except Exception as e:  # noqa: BLE001 - the block arrives as an API error
        if is_budget_block(e):
            return
        raise RuntimeError(f"Seasonal call failed, but not on budget: {e}") from e
    raise RuntimeError("Seasonal call succeeded: budget missing or not exhausted (uv run python -m gateway.budget exhaust)")


CHECKS = [
    ("cli", check_cli),
    ("model_service", check_model_service),
    ("genie", check_genie),
    ("tools", check_tools),
    ("skill", check_skill),
    ("policies", check_policies),
    ("apps", check_apps),
    ("agent", check_agent),
    ("seasonal", check_seasonal),
    ("approval", check_approval),
    ("skill_tools", check_skill_tools),
    ("mcp", check_mcp),
    ("budget_block", check_budget_block),
]


def main(cfg: Config | None = None, checks=None) -> int:
    cfg = cfg or load_config()
    for name, fn in checks or CHECKS:
        try:
            fn(cfg)
        except (CliError, Exception) as e:  # noqa: BLE001 - report, don't crash
            print(f"FAIL {name}: {e}")
            return 1
        print(f"ok   {name}")
    print("Preflight passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
