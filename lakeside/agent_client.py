"""Call the deployed lakeside-support agent as a given persona (Databricks CLI profile).

Uses `agentbricks endpoint invoke`, which injects the profile's Databricks OAuth token, so the
agent's user-auth tools (Genie, UC functions) run with that persona's permissions.

    uv run python -m lakeside.agent_client --profile lakeside-seasonal "Where is order 10587?"
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import uuid
from dataclasses import dataclass, field

APP = "agent-bricks-lakeside-support"


def build_body(text: str | None, *, session_id: str, actor: str, invocation_id: str | None = None,
               approve_call_ids: list[str] | None = None) -> dict:
    inp: dict = {"messages": [] if text is None else [{"role": "user", "content": text}], "actor": actor}
    if approve_call_ids:
        inp["resume"] = {"decisions": [{"type": "approve", "call_id": c} for c in approve_call_ids]}
    return {"id": invocation_id or str(uuid.uuid4()), "session_id": session_id, "input": inp}


def build_command(body: dict, *, profile: str) -> list[str]:
    return ["agentbricks", "-p", profile, "-o", "json", "endpoint", "invoke", APP,
            "--path", "/api/invocations", "--routing-key", body["session_id"], "--json", json.dumps(body)]


def cli_env(base: dict | None = None) -> dict:
    env = dict(os.environ if base is None else base)
    env.update(MSYS_NO_PATHCONV="1", AGENTBRICKS_DISABLE_AGENT_HINT="1", PYTHONIOENCODING="utf-8", NO_COLOR="1")
    return env


@dataclass
class Result:
    status: str
    text: str
    tool_names: list[str] = field(default_factory=list)
    pending: list[tuple[str, str]] = field(default_factory=list)
    raw: dict = field(default_factory=dict)


def parse_result(raw: dict) -> Result:
    if "body" in raw and "status_code" in raw:  # `agentbricks -o json` envelope
        raw = raw["body"]
    out = raw.get("output") or {}
    items = out.get("output", []) if isinstance(out, dict) else []
    texts, tools, pending = [], [], []
    for it in items:
        if it.get("type") == "interrupt":
            pending += [(a["name"], a["call_id"]) for a in it.get("value", {}).get("action_requests", [])]
            continue
        tools += [t.get("name") for t in it.get("tool_calls") or []]
        if it.get("role") == "assistant" and isinstance(it.get("content"), str) and it["content"]:
            texts.append(it["content"])
    # The invocation can complete while the agent run itself is paused for approval.
    status = (out.get("status") if isinstance(out, dict) else "") or raw.get("status") or ""
    return Result(status=status, text=texts[-1] if texts else "", tool_names=tools, pending=pending, raw=raw)


class AgentCallError(RuntimeError):
    pass


def invoke(text: str | None, *, session_id: str, actor: str, profile: str = "DEFAULT",
           approve_call_ids: list[str] | None = None, timeout: int = 300) -> Result:
    body = build_body(text, session_id=session_id, actor=actor, approve_call_ids=approve_call_ids)
    p = subprocess.run(build_command(body, profile=profile), capture_output=True, text=True,
                       encoding="utf-8", env=cli_env(), timeout=timeout)
    if p.returncode != 0:
        raise AgentCallError((p.stdout + p.stderr).strip())
    return parse_result(json.loads(p.stdout))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("text")
    ap.add_argument("--profile", default="DEFAULT")
    ap.add_argument("--session", default=None)
    ap.add_argument("--actor", default=None)
    a = ap.parse_args()
    sid = a.session or str(uuid.uuid4())
    r = invoke(a.text, session_id=sid, actor=a.actor or a.profile, profile=a.profile)
    print(f"[session {sid}] status={r.status} tools={r.tool_names} pending={r.pending}\n\n{r.text}")
