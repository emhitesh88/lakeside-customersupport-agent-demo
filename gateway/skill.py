"""Unity Gateway skill `refund_policy`: Lakeside remedy rules shared by the agent, Claude Code and Omnigent.

Run: uv run python -m gateway.skill
"""
from __future__ import annotations

import io
from pathlib import Path

from databricks.sdk import WorkspaceClient

from data.policy_text import REMEDY_RULES
from lakeside.config import Config, load_config
from lakeside.dbx import CliError, cli as _cli

SKILL_ID = "refund_policy"
BUNDLE_NAME = "refund-policy"  # SKILL.md name must be kebab-case
DESCRIPTION = ("Decide the correct remedy (replacement, refund or store credit) for a Lakeside Outfitters "
               "order that arrived damaged or late, applying Premium goodwill and the $150 approval rule.")
LOCAL_SKILL = Path(__file__).resolve().parent.parent / "skills" / SKILL_ID / "SKILL.md"


def cli(*args, cfg: Config, json_body=None):
    return _cli(*args, json_body=json_body, profile=cfg.profile)


def render_skill_md() -> str:
    return (f"---\nname: {BUNDLE_NAME}\ndescription: {DESCRIPTION}\n---\n\n"
            "# Lakeside refund policy\n\n"
            "Use this skill whenever a customer reports a damaged or late order.\n\n"
            "1. Look up the order facts first (status, promised vs actual delivery, order value, customer tier).\n"
            "2. Check the customer's remembered preference (refund vs store credit).\n"
            "3. Apply the rules below, show the calculation, and cite the policy document.\n\n"
            "## Rules\n\n" + REMEDY_RULES + "\n")


def upload_path(cfg: Config) -> str:
    return f"/Skills/{cfg.catalog}/{cfg.schema}/{SKILL_ID}/SKILL.md"


def upload(cfg: Config, path: str, text: str) -> None:
    WorkspaceClient(profile=cfg.profile).files.upload(path, io.BytesIO(text.encode("utf-8")), overwrite=True)


def resource(cfg: Config) -> str:
    return f"skills/{cfg.uc_name(SKILL_ID)}"


def ensure_skill(cfg: Config, grant: bool = True) -> None:
    text = render_skill_md()
    LOCAL_SKILL.parent.mkdir(parents=True, exist_ok=True)
    LOCAL_SKILL.write_text(text, encoding="utf-8")
    try:
        cli("ai-gateway", "get-skill", resource(cfg), cfg=cfg)
    except CliError as e:
        if not e.not_found:
            raise
        cli("ai-gateway", "create-skill", cfg.schema_resource, SKILL_ID, "--comment", DESCRIPTION, cfg=cfg)
    upload(cfg, upload_path(cfg), text)
    cli("ai-gateway", "finalize-skill", resource(cfg), cfg=cfg)
    if grant:
        grant_read(cfg)


def grant_read(cfg: Config) -> None:
    """Skills are read like volumes: READ_VOLUME lets a principal load the bundle."""
    cli("grants", "update", "skill", cfg.uc_name(SKILL_ID), cfg=cfg,
        json_body={"changes": [{"principal": p, "add": ["READ_VOLUME"]} for p in (cfg.care_group, cfg.seasonal_group)]})


if __name__ == "__main__":
    ensure_skill(load_config())
    print("skill ready")
