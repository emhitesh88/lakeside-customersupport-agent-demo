"""lakeside-support-mcp: exposes the deployed lakeside-support agent as an MCP tool.

Runs as a Databricks App (streamable HTTP at /mcp). It calls the agent app's /api/invocations as
this app's own service principal, a least-privilege identity (member of the Seasonal Associates
group): external callers get masked contact data and no store-credit tool.

Unity Gateway registers it as MCP service `lakeside_support_agent`, so Claude Code reaches it
through the Gateway with EXECUTE governance, tool selectors and usage tracking.
"""
from __future__ import annotations

import os
import uuid

import requests
from mcp.server.fastmcp import FastMCP

AGENT_APP = os.environ.get("LAKESIDE_AGENT_APP", "agent-bricks-lakeside-support")
ACTOR = "claude-code-mcp"

mcp = FastMCP("lakeside-support", stateless_http=True, json_response=True)


def invocation_body(question: str, *, session_id: str, invocation_id: str | None = None) -> dict:
    return {"id": invocation_id or str(uuid.uuid4()), "session_id": session_id,
            "input": {"messages": [{"role": "user", "content": question}], "actor": ACTOR}}


def answer_text(resp: dict) -> str:
    out = resp.get("output") or {}
    items = out.get("output", []) if isinstance(out, dict) else []
    if any(i.get("type") == "interrupt" for i in items):
        return "The agent paused for human approval; approve it in the Lakeside chat UI."
    texts = [i["content"] for i in items
             if i.get("role") == "assistant" and isinstance(i.get("content"), str) and i["content"]]
    return texts[-1] if texts else "(no answer)"


def _agent() -> tuple[str, str]:
    from databricks.sdk import WorkspaceClient

    w = WorkspaceClient()
    url = w.apps.get(AGENT_APP).url.rstrip("/")
    token = w.config.authenticate()["Authorization"].split(" ", 1)[1]
    return url, token


@mcp.tool()
def ask_lakeside_support(question: str) -> str:
    """Ask the Lakeside Outfitters customer support agent about orders, shipping delays, returns,
    refunds, warranty or store credit. It looks up order data and cites the policy it applies."""
    url, token = _agent()
    sid = str(uuid.uuid4())
    r = requests.post(f"{url}/api/invocations", json=invocation_body(question, session_id=sid),
                      headers={"Authorization": f"Bearer {token}", "X-Routing-Key": sid}, timeout=300)
    r.raise_for_status()
    return answer_text(r.json())


app = mcp.streamable_http_app()
