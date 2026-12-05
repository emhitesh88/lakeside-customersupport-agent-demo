"""Run the Omnigent support-ops agent headlessly with workspace values from config.local.toml.

Renders omnigent/support-ops.yaml from the template, then runs it.
Run: uv run python -m scripts.omnigent_run "Which delayed orders qualify for the 15% credit?" [--harness codex]
Needs: uv tool install --python 3.12 "omnigent[databricks]"
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from lakeside.config import Config, load_config

OMNI_DIR = Path(__file__).resolve().parent.parent / "omnigent"
TEMPLATE = OMNI_DIR / "support-ops.yaml.template"
AGENT_YAML = OMNI_DIR / "support-ops.yaml"  # rendered, git-ignored
_PLACEHOLDER = re.compile(r"\{\{([A-Z_]+)\}\}")


def render(cfg: Config, harness: str = "claude-sdk") -> str:
    """Fill the template from config. A local `omnigent run` does not expand ${VAR}, so we render."""
    if not cfg.genie_space_id:
        raise ValueError("genie_space_id missing from config.local.toml")
    values = {"HOST": cfg.host.rstrip("/"), "PROFILE": cfg.profile, "CATALOG": cfg.catalog,
              "SCHEMA": cfg.schema, "GENIE_SPACE_ID": cfg.genie_space_id}
    text = _PLACEHOLDER.sub(lambda m: values[m.group(1)], TEMPLATE.read_text(encoding="utf-8"))
    return text.replace("  harness: claude-sdk\n", f"  harness: {harness}\n", 1)


def command(prompt: str) -> list[str]:
    return [shutil.which("omnigent") or "omnigent", "run", str(AGENT_YAML), "-p", prompt]


def main(argv: list[str]) -> int:
    harness = argv[argv.index("--harness") + 1] if "--harness" in argv else "claude-sdk"
    prompt = next(a for i, a in enumerate(argv) if not a.startswith("--") and (i == 0 or argv[i - 1] != "--harness"))
    AGENT_YAML.write_text(render(load_config(), harness), encoding="utf-8")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    return subprocess.run(command(prompt), env=env).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
