"""Thin wrapper over the Databricks CLI (resource lifecycle goes through the CLI)."""
from __future__ import annotations

import json
import subprocess
from typing import Any, Callable

BANNER = "Databricks skills are not installed"
NOT_FOUND_MARKERS = ("RESOURCE_DOES_NOT_EXIST", "NOT_FOUND", "does not exist", "Not Found")


class CliError(RuntimeError):
    @property
    def not_found(self) -> bool:
        text = str(self)
        return any(m in text for m in NOT_FOUND_MARKERS) or "not found" in text.lower()


def _parse(out: str) -> Any:
    lines = [l for l in out.splitlines() if BANNER not in l]
    text = "\n".join(lines).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def cli(*args: str, json_body: dict | list | None = None, profile: str = "DEFAULT", output_json: bool = True) -> Any:
    cmd = ["databricks", *args]
    if json_body is not None:
        cmd += ["--json", json.dumps(json_body)]
    cmd += ["--profile", profile]
    if output_json:
        cmd += ["-o", "json"]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if res.returncode != 0:
        raise CliError((res.stderr or res.stdout).strip())
    return _parse(res.stdout)


def sql(statement: str, profile: str = "DEFAULT", warehouse_id: str | None = None) -> list[dict]:
    args = ["experimental", "aitools", "tools", "query", statement]
    if warehouse_id:
        args += ["--warehouse", warehouse_id]
    out = cli(*args, profile=profile, output_json=False)
    return out if isinstance(out, list) else []


def exists(fn: Callable[[], Any]) -> bool:
    try:
        fn()
        return True
    except CliError as e:
        if e.not_found:
            return False
        raise
