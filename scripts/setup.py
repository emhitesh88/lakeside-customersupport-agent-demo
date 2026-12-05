"""Build the whole demo, idempotently, in dependency order.

Every step is an `ensure_*` that leaves existing resources in place, so re-running is safe.
Two things stay manual (and are printed at the end): the account-level budget, and the Claude Code
wiring (`claude-code/setup.ps1` prints the commands for the presenter to run).

Run: uv run python -m scripts.setup [--from STEP] [--only STEP] [--skip-deploy]
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from lakeside.config import Config, load_config
from lakeside.dbx import cli as _cli

AGENT_APP = "agent-bricks-lakeside-support"
AGENT_NAME = "lakeside-support"


def cli(*args, cfg: Config, json_body=None):
    return _cli(*args, json_body=json_body, profile=cfg.profile)


def agent_app_grants(cfg: Config) -> None:
    """Both personas may open the chat UI; the app's SP may use the schema and load the skill."""
    cli("apps", "update-permissions", AGENT_APP, cfg=cfg, json_body={"access_control_list": [
        {"group_name": cfg.care_group, "permission_level": "CAN_USE"},
        {"group_name": cfg.seasonal_group, "permission_level": "CAN_USE"}]})
    app_sp = cli("apps", "get", AGENT_APP, cfg=cfg)["service_principal_client_id"]
    cli("grants", "update", "catalog", cfg.catalog, cfg=cfg,
        json_body={"changes": [{"principal": app_sp, "add": ["USE_CATALOG"]}]})
    cli("grants", "update", "schema", f"{cfg.catalog}.{cfg.schema}", cfg=cfg,
        json_body={"changes": [{"principal": app_sp, "add": ["USE_SCHEMA"]}]})
    cli("grants", "update", "skill", cfg.uc_name("refund_policy"), cfg=cfg,
        json_body={"changes": [{"principal": app_sp, "add": ["READ_VOLUME"]}]})


STAGE_IGNORE = (".venv", "__pycache__", ".pytest_cache", ".agentbricks", ".databricks", "tests")


def stage_agent(project: Path, dest: Path) -> Path:
    """Copy the agent project out of the git repo before deploying.

    `agentbricks deploy` skips git-ignored files, and agent.toml / app.yaml are git-ignored here
    because they hold workspace IDs. A copy outside the repo uploads them.
    """
    out = dest / project.name
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(project, out, ignore=shutil.ignore_patterns(*STAGE_IGNORE))
    return out


def deploy_agent(cfg: Config) -> None:
    from scripts.render_agent import PROJECT

    env = {**os.environ, "MSYS_NO_PATHCONV": "1", "AGENTBRICKS_DISABLE_AGENT_HINT": "1",
           "PYTHONIOENCODING": "utf-8", "NO_COLOR": "1"}
    stage = stage_agent(PROJECT, Path(tempfile.gettempdir()) / "lakeside-agent-stage")
    subprocess.run(["agentbricks", "-p", cfg.profile, "deploy", AGENT_NAME, "--source", "."],
                   cwd=stage, env=env, check=True)
    shutil.copy2(stage / "app.yaml", PROJECT / "app.yaml")  # keep deploy's env entries for the next run


def _step(module: str, fn: str, *args):
    def run(cfg: Config):
        mod = __import__(module, fromlist=[fn])
        return getattr(mod, fn)(cfg, *args)
    return run


def _budget_prep(cfg: Config) -> None:
    from gateway import budget

    budget.tag_model_service(cfg)
    budget.ensure_runtime_group(cfg)


def _mcp_service(cfg: Config) -> None:
    from gateway import mcp_service as m

    bridge = m.deploy_bridge(cfg)
    m.grant_bridge_identity(cfg, bridge)
    m.ensure_connection(cfg, bridge["url"])
    m.ensure_mcp_service(cfg)


STEPS = [
    ("data", _step("data.load", "load")),
    ("identities", _step("gateway.identity", "ensure_identities")),
    ("genie", _step("gateway.genie", "ensure_genie_space")),
    ("tools", _step("gateway.tools", "ensure_tools")),
    ("skill", _step("gateway.skill", "ensure_skill")),
    ("model_service", _step("gateway.model_service", "ensure_model_service")),
    ("render_agent", _step("scripts.render_agent", "write")),
    ("deploy_agent", deploy_agent),
    ("agent_app_grants", agent_app_grants),
    ("judge", _step("quality.judge", "register_judge")),
    ("policies", _step("gateway.policies", "apply")),
    ("budget_prep", _budget_prep),
    ("mcp_service", _mcp_service),
    ("dashboard", _step("dashboards.deploy", "deploy")),
]

MANUAL = """
Manual steps left:
  1. Budget "Lakeside agents" in the account console: docs/notes/budget.md
  2. Claude Code: powershell -ExecutionPolicy Bypass -File claude-code/setup.ps1  (prints commands; run them yourself)
  3. uv run python -m scripts.preflight
"""


def main(argv: list[str]) -> int:
    names = [n for n, _ in STEPS]
    start = names.index(argv[argv.index("--from") + 1]) if "--from" in argv else 0
    only = argv[argv.index("--only") + 1] if "--only" in argv else None
    for name, fn in STEPS[start:]:
        if (only and name != only) or (name == "deploy_agent" and "--skip-deploy" in argv):
            continue
        print(f"== {name}", flush=True)
        fn(load_config())  # reload: earlier steps write IDs (SP, Genie space) into config.local.toml
    print(MANUAL)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
