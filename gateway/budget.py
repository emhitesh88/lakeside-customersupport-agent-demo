"""Budget "Lakeside agents": Unity Gateway spend limits for the demo personas.

The budget itself is an ACCOUNT console object (Usage → Budgets → Create budget). It is created by
hand following docs/notes/budget.md; `budget_spec()` (also written to gateway/budget.json) is the
reference for those clicks. This module scripts everything around it:

- tag the model service `project=lakeside` so the budget only covers this demo's service;
- put the deployed agent's app service principal in group `lakeside_agent_runtime`, which gets a
  higher override (per-user overrides can only be HIGHER than the default per-user threshold);
- `exhaust_seasonal_budget()` burns the Seasonal Associate's tiny daily budget so the block shows.

    uv run python -m gateway.budget prepare     # tag + runtime group + write budget.json
    uv run python -m gateway.budget exhaust     # used by scripts/reset
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from gateway.identity import _items, ensure_group, ensure_member
from gateway.model_service import SERVICE_ID
from lakeside.config import Config, load_config
from lakeside.dbx import CliError, cli as _cli

TAG_KEY, TAG_VALUE = "project", "lakeside"
RUNTIME_GROUP = "lakeside_agent_runtime"
APP_NAME = "agent-bricks-lakeside-support"
SEASONAL_DAILY_USD = 0.05
CARE_LEAD_DAILY_USD = 20.0
RUNTIME_DAILY_USD = 50.0
RATE_LIMIT_WAIT_S = 21  # Seasonal group is limited to 3 requests/minute on the model service
SPEC_FILE = Path(__file__).resolve().parent / "budget.json"


def cli(*args, cfg: Config, json_body=None):
    return _cli(*args, json_body=json_body, profile=cfg.profile)


def tag_model_service(cfg: Config) -> None:
    try:
        cli("entity-tag-assignments", "create", cfg.uc_name(SERVICE_ID), TAG_KEY, "model-services",
            "--tag-value", TAG_VALUE, cfg=cfg)
    except CliError as e:
        if "already exists" not in str(e).lower():
            raise


def ensure_runtime_group(cfg: Config) -> str:
    """Account group holding the agent app's service principal (for the higher budget override)."""
    app = cli("apps", "get", APP_NAME, cfg=cfg)
    client_id = app["service_principal_client_id"]
    rows = _items(_cli("workspace-iam-v2", "list-service-principals-proxy", profile=cfg.profile), "service_principals")
    sp = next(r for r in rows if r.get("application_id") == client_id)
    gid = ensure_group(cfg, RUNTIME_GROUP)
    ensure_member(cfg, gid, str(sp["service_principal_id"]))
    return gid


def budget_spec(cfg: Config) -> dict:
    return {
        "name": "Lakeside agents",
        "resource_type": "Unity Gateway",
        "workspaces": ["<this workspace>"],
        "resource_tags": {TAG_KEY: TAG_VALUE},
        "per_user_default": {"daily_usd": SEASONAL_DAILY_USD, "actions": ["Block usage"]},
        "overrides": [
            {"group": cfg.care_group, "daily_usd": CARE_LEAD_DAILY_USD},
            {"group": RUNTIME_GROUP, "daily_usd": RUNTIME_DAILY_USD},
        ],
        "shared_threshold": {"monthly_usd": 100, "actions": ["Send email"]},
    }


def is_budget_block(error: Exception) -> bool:
    text = str(error).lower()
    return "budget" in text and "rate limit" not in text


def exhaust(call, *, max_calls: int = 200, max_seconds: int = 600, sleep=time.sleep, clock=time.monotonic) -> dict:
    """Call `call()` until a budget block, waiting out rate limits. Returns {'blocked', 'calls'}."""
    import openai

    start, calls = clock(), 0
    while calls < max_calls and clock() - start < max_seconds:
        calls += 1
        try:
            call()
        except openai.RateLimitError:
            sleep(RATE_LIMIT_WAIT_S)
        except Exception as e:  # noqa: BLE001 - any budget error shape counts
            if is_budget_block(e):
                return {"blocked": True, "calls": calls}
            raise
    return {"blocked": False, "calls": calls}


def exhaust_seasonal_budget(cfg: Config, **kw) -> dict:
    from lakeside import gw

    client = gw.client(cfg, profile=cfg.seasonal_profile)

    def call():
        client.chat.completions.create(
            model=cfg.uc_name(SERVICE_ID), max_tokens=2000,
            messages=[{"role": "user", "content": "Write a detailed 1500-word guide to caring for a tent."}])

    return exhaust(call, **kw)


if __name__ == "__main__":
    cfg = load_config()
    if (sys.argv[1:] or ["prepare"])[0] == "exhaust":
        print(exhaust_seasonal_budget(cfg))
    else:
        tag_model_service(cfg)
        ensure_runtime_group(cfg)
        SPEC_FILE.write_text(json.dumps(budget_spec(cfg), indent=2) + "\n", encoding="utf-8")
        print(f"tagged {cfg.uc_name(SERVICE_ID)} {TAG_KEY}={TAG_VALUE}; group {RUNTIME_GROUP} ready; wrote {SPEC_FILE.name}")
