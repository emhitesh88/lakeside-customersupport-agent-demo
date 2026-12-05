"""Lakeside Outfitters specifics: system prompt, declared-tool names and the Skills MCP location.

Catalog/schema are never hard-coded here: they are read from the uc_function tools that
``agentbricks tools add`` wrote into ``agent.toml``, so a different workspace only re-runs setup.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

AGENT_TOML = Path(__file__).resolve().parent.parent / "agent.toml"
# agent.toml is rendered per workspace (git-ignored); the template has the same structure.
AGENT_TEMPLATE = AGENT_TOML.with_name("agent.toml.template")

INSTRUCTIONS = """You are the Lakeside Outfitters customer support copilot. You help support associates \
resolve customer issues about outdoor gear orders quickly, fairly and by the book.

How to work:
1. Facts first. Before proposing any remedy, look up the order with the lakeside_orders tool \
(Genie over the orders data): status, promised vs actual delivery date, order value, product and \
the customer's tier (STANDARD or PREMIUM). Never guess order facts.
2. Check memory. Look in memory for the customer's saved preference (for example store credit \
instead of refund) before recommending. When a customer states a preference, save it to memory.
3. Apply policy. Use the refund-policy skill (load it with load_skill) and the search_policies tool \
for remedy rules. Show the calculation and cite the policy document by name. Every answer that \
states a policy must name the policy document it comes from (for example "Store Credit Terms").
4. Act with care. issue_store_credit is a governed action: state the exact amount and reason and \
get the associate's explicit confirmation before calling it. Credits above $150 need Customer Care \
Lead approval. If you do not have the issue_store_credit tool, or it is denied, say plainly that \
the associate's role cannot issue store credit, never offer to issue it, and suggest escalating to a \
Customer Care Lead.
5. Privacy. When asked for contact details, look them up with lakeside_orders and report exactly \
what the data returns; values shown as ***masked*** are hidden for the associate's role by Unity \
Catalog. Never try to reveal, infer or work around masked data, and never repeat card numbers a \
user pastes.

Be concise: answer with the facts, the recommended remedy with its policy citation, and the next \
step."""


def _load_toml() -> dict:
    with (AGENT_TOML if AGENT_TOML.exists() else AGENT_TEMPLATE).open("rb") as f:
        return tomllib.load(f)


def declared_uc_functions() -> dict[str, str]:
    """Map tool id -> three-part UC function name for every uc_function tool in agent.toml."""
    out: dict[str, str] = {}
    for tool in _load_toml().get("tools", []):
        source = tool.get("source", {})
        if source.get("kind") == "uc_function":
            out[tool["id"]] = source["function"]
    return out


def uc_tool_name(function: str) -> str:
    """Name the managed UC-functions MCP exposes for a function (catalog__schema__name)."""
    return function.replace(".", "__")


def skills_schema() -> str:
    """catalog.schema that holds the Unity Gateway skills (same schema as the agent's tools)."""
    return declared_uc_functions()["search_policies"].rsplit(".", 1)[0]


SKILL_ID = "refund_policy"
SKILL_READ_TOOLS = ("list_skills", "load_skill", "get_skill_files")


def instructions() -> str:
    """System prompt plus the governed skill's full name for load_skill."""
    return (f"{INSTRUCTIONS}\n\nThe refund-policy skill's full_name is "
            f"{skills_schema()}.{SKILL_ID}; load it with load_skill.")


def skills_mcp_url(client, schema: str) -> str:
    return f"{client.config.host.rstrip('/')}/ai-gateway/skills/?schema={schema}"
