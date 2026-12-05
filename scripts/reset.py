"""Put the demo back to its pre-talk state. Safe to run any number of times.

1. Restore rate limits, service policies and every grant (anything revoked on stage comes back).
2. Clear the Care Lead's long-term memory in the agent's memory store.
3. Re-plant the hero memory: as the Care Lead, tell the agent Jordan Ellis prefers store credit.
   Nothing in the data says so (preferred_remedy is NULL), so the answer on stage proves recall.
4. Burn the Seasonal Associate's daily budget so the "budget exhausted" beat is ready.
5. Warm up the warehouse, apps and model by asking every runbook question once.

Run: uv run python -m scripts.reset
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import uuid

from lakeside.config import Config, load_config
from lakeside.dbx import CliError

MEMORY_STORE = "lakeside-support-peboud-memory"
PREFERENCE = ("FYI for future cases: Jordan Ellis told us they always prefer store credit over refunds. "
              "Please remember that preference.")
RUNBOOK_QUESTIONS = (
    "What's the status of order 10423?",
    "Order 10423 arrived damaged. What remedy does our policy allow, and what does the customer prefer?",
    "Order 10587 is late. What can we offer the customer?",
    "What is the customer's email for order 10423?",
)


def rows(out) -> list[dict]:
    if isinstance(out, list):
        return out
    for v in (out or {}).values():
        if isinstance(v, list):
            return v
    return []


def _agentbricks(*args: str, cfg: Config):
    env = {**os.environ, "AGENTBRICKS_DISABLE_AGENT_HINT": "1", "NO_COLOR": "1", "PYTHONIOENCODING": "utf-8"}
    res = subprocess.run(["agentbricks", "-p", cfg.profile, "-o", "json", *args],
                         capture_output=True, text=True, encoding="utf-8", env=env)
    if res.returncode != 0:
        raise CliError((res.stderr or res.stdout).strip())
    text = res.stdout.strip()
    return json.loads(text) if text.startswith(("{", "[")) else text


def restore_limits_and_grants(cfg: Config) -> None:
    from gateway import mcp_service, policies, skill, tools
    from gateway.model_service import ensure_model_service
    from scripts.setup import agent_app_grants

    ensure_model_service(cfg)          # rate limits + EXECUTE for both persona groups
    tools.grant_functions(cfg)         # issue_store_credit EXECUTE back to Care Leads
    skill.grant_read(cfg)
    agent_app_grants(cfg)
    policies.apply(cfg)
    mcp_service.grant_execute(cfg)


AGENT_APP = "agent-bricks-lakeside-support"


def memory_actor_id(host: str, user_id: str, actor: str) -> str:
    """The id the deployed agent stores memory under.

    runtime/adapter.py namespaces the client's `actor` with databricks_agentkit's
    RequestAuthContext.namespace: sha256 of [host without scheme, workspace id, app name,
    X-Forwarded-User ("<user id>@<workspace id>"), "actor", actor]. Verified live on 2026-12-05.
    """
    bare = re.sub(r"^https?://", "", host).rstrip("/")
    m = re.match(r"adb-(\d+)\.", bare)
    if not m:
        raise ValueError(f"cannot read the workspace id from host {bare!r}")
    ws = m.group(1)
    material = json.dumps([bare, ws, AGENT_APP, f"{user_id}@{ws}", "actor", actor], separators=(",", ":"))
    return hashlib.sha256(material.encode()).hexdigest()


def _user_id(cfg: Config) -> str:
    from lakeside.dbx import cli

    return str(cli("current-user", "me", profile=cfg.profile)["id"])


def _care_lead_actor(cfg: Config) -> str:
    return memory_actor_id(cfg.host, _user_id(cfg), cfg.user_email)


def _memory_entries(cfg: Config, actor: str) -> list[dict]:
    return rows(_agentbricks("memory", "entries", "list", "--store", MEMORY_STORE, "--actor-id", actor, cfg=cfg))


def clear_memory(cfg: Config) -> None:
    actor = _care_lead_actor(cfg)
    for entry in _memory_entries(cfg, actor):
        _agentbricks("memory", "entries", "delete", entry["name"], "--store", MEMORY_STORE, "--yes", cfg=cfg)
    left = _memory_entries(cfg, actor)
    if left:
        raise RuntimeError(f"{len(left)} memory entries left after clearing")


def plant_preference(cfg: Config) -> None:
    from lakeside.agent_client import invoke

    r = invoke(PREFERENCE, session_id=str(uuid.uuid4()), actor=cfg.user_email, profile=cfg.profile)
    if r.status != "completed" or "remember" not in r.tool_names:
        raise RuntimeError(f"preference not saved: status={r.status} tools={r.tool_names}")
    if not _memory_entries(cfg, _care_lead_actor(cfg)):  # proves memory_actor_id still matches the agent
        raise RuntimeError("preference saved but not found under the computed actor id; check memory_actor_id")


def exhaust_budget(cfg: Config) -> None:
    from gateway.budget import exhaust_seasonal_budget

    out = exhaust_seasonal_budget(cfg)
    if not out["blocked"]:
        print(f"  WARNING: Seasonal not blocked after {out['calls']} calls. Is the budget created? docs/notes/budget.md")


def warm_up(cfg: Config) -> None:
    from lakeside import agent_client

    for q in RUNBOOK_QUESTIONS:  # throwaway actor: warming must not write the Care Lead's memory
        for attempt in (1, 2):   # a cold Genie/warehouse can time out once (HTTP 504)
            try:
                r = agent_client.invoke(q, session_id=str(uuid.uuid4()), actor=f"warmup-{uuid.uuid4()}",
                                        profile=cfg.profile)
                print(f"  {r.status:<11} {q}")
                break
            except agent_client.AgentCallError as e:
                if attempt == 2:
                    print(f"  FAILED      {q}: {str(e)[:120]}")


STEPS = [
    ("restore_limits_and_grants", restore_limits_and_grants),
    ("clear_memory", clear_memory),
    ("plant_preference", plant_preference),
    ("exhaust_budget", exhaust_budget),
    ("warm_up", warm_up),
]


def main(argv: list[str]) -> int:
    cfg = load_config()
    skip = set(argv[argv.index("--skip") + 1].split(",")) if "--skip" in argv else set()
    for name, fn in STEPS:
        if name in skip:
            continue
        print(f"== {name}", flush=True)
        fn(cfg)
    print("Reset done. Next: uv run python -m scripts.preflight")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
