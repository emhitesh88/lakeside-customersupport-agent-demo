"""Extra MCP servers offered to the agent, on top of those declared in ``agent.toml``.

Lakeside adds the Unity Gateway Skills MCP for its schema, so the agent can load the governed
``refund-policy`` skill. It authenticates as the app service principal (READ_VOLUME on the skill);
``agent.py`` omits it with a warning if it cannot connect.
"""

from agents.mcp import create_static_tool_filter
from databricks.sdk import WorkspaceClient
from databricks_openai.agents import McpServer

from agent.lakeside import SKILL_READ_TOOLS, skills_mcp_url, skills_schema


def build_mcp_servers() -> list[McpServer]:
    client = WorkspaceClient()
    return [
        McpServer(
            url=skills_mcp_url(client, skills_schema()),
            name="lakeside_skills",
            workspace_client=client,
            # Read-only: the Skills MCP also offers create/update/delete_skill.
            tool_filter=create_static_tool_filter(allowed_tool_names=list(SKILL_READ_TOOLS)),
        )
    ]
