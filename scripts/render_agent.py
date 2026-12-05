"""Render the agent's workspace-specific config from committed templates.

agent.toml and app.yaml hold workspace names and IDs, so they are git-ignored. The repo carries
agent.toml.template / app.yaml.template; this writes the real files from config.local.toml.

Run: uv run python -m scripts.render_agent
"""
from __future__ import annotations

import re
from pathlib import Path

from lakeside.config import Config, load_config

PROJECT = Path(__file__).resolve().parent.parent / "agents" / "lakeside-support"
AGENT_TEMPLATE = PROJECT / "agent.toml.template"
APP_TEMPLATE = PROJECT / "app.yaml.template"
_PLACEHOLDER = re.compile(r"\{\{([A-Z_]+)\}\}")


def render_agent_toml(cfg: Config) -> str:
    if not cfg.genie_space_id:
        raise ValueError("genie_space_id missing from config.local.toml; run setup's Genie step first")
    values = {"CATALOG": cfg.catalog, "SCHEMA": cfg.schema, "GENIE_SPACE_ID": cfg.genie_space_id}
    return _PLACEHOLDER.sub(lambda m: values[m.group(1)], AGENT_TEMPLATE.read_text(encoding="utf-8"))


def write(cfg: Config, project: Path = PROJECT) -> None:
    """Always (re)write agent.toml; seed app.yaml only if missing, since deploy adds env entries to it."""
    (project / "agent.toml").write_text(render_agent_toml(cfg), encoding="utf-8")
    app = project / "app.yaml"
    if not app.exists():
        app.write_text(APP_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")


if __name__ == "__main__":
    write(load_config())
    print(f"wrote {PROJECT / 'agent.toml'}")
