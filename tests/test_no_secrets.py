"""No workspace-identifying value or secret may be in a tracked file (the repo is public).

Forbidden values come from the git-ignored config.local.toml and .secrets/, plus anything that
looks like a Databricks PAT. Skipped when there is no local config (CI).
"""
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import urlparse

import pytest

ROOT = Path(__file__).resolve().parent.parent
LOCAL = ROOT / "config.local.toml"
SECRETS = ROOT / ".secrets"
PAT = re.compile(r"dapi[0-9a-f]{20,}")


def _tracked() -> list[Path]:
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout
    return [ROOT / p for p in out.splitlines() if (ROOT / p).is_file()]


def forbidden_values() -> dict[str, str]:
    import tomllib

    cfg = tomllib.loads(LOCAL.read_text(encoding="utf-8"))
    host = urlparse(cfg["host"]).netloc
    vals = {"host": host, "user_email": cfg["user_email"], "workspace_id": host.split(".")[0].removeprefix("adb-")}
    for key in ("sp_app_id", "genie_space_id", "agent_sp", "experiment_id", "warehouse_id"):
        if cfg.get(key):
            vals[key] = str(cfg[key])
    for f in SECRETS.glob("*.json") if SECRETS.exists() else []:
        data = json.loads(f.read_text(encoding="utf-8"))
        for k, v in data.items():
            if isinstance(v, str) and len(v) >= 8:
                vals[f"{f.stem}.{k}"] = v
    return vals


@pytest.mark.skipif(not LOCAL.exists(), reason="no config.local.toml (CI)")
def test_no_secrets_in_repo():
    vals = forbidden_values()
    hits = []
    for path in _tracked():
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        rel = path.relative_to(ROOT).as_posix()
        hits += [f"{rel}: {name}" for name, v in vals.items() if v and v in text]
        if PAT.search(text):
            hits.append(f"{rel}: dapi token")
    assert not hits, "\n".join(hits)
