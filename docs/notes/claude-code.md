# Claude Code → Unity Gateway (model + agent as MCP)

Two beats in one terminal:

1. **Claude Code runs on Hitesh's own Anthropic subscription, through Unity Gateway.** The
   provider service `anthropichitesh` holds the key. Claude Code points at the Gateway's Anthropic
   endpoint, so its usage shows up in Gateway usage tracking, budgets and inference tables like
   any other model call.
2. **The deployed Lakeside agent is a tool in Claude Code.** It is published as the Unity Gateway
   MCP service `lakeside_support_agent`. Only Care Leads have EXECUTE on it.

```
Claude Code ──► <host>/ai-gateway/mcp-services/<catalog>.<schema>.lakeside_support_agent  (EXECUTE: lakeside_care_leads)
                 └─► UC HTTP connection lakeside_support_agent_conn (schema-level, OAuth M2M)
                      └─► Databricks App lakeside-support-mcp  (/mcp, FastMCP, tool ask_lakeside_support)
                           └─► agent app /api/invocations, as the bridge app's own SP
```

The bridge app's service principal belongs to `lakeside_seasonal_associates`, so a caller from
outside the chat UI gets **least privilege**: contact data comes back `***masked***` and there is
no store-credit tool. Approvals stay in the chat UI.

## Set up (presenter runs this, not a script)

```powershell
uv run python -m gateway.mcp_service                               # deploys bridge, grants, connection, MCP service (idempotent)
powershell -ExecutionPolicy Bypass -File claude-code/setup.ps1     # PRINTS the env vars + `claude mcp add` lines; run them yourself
```

`setup.ps1` prints these lines (host and names come from `config.local.toml`):

- `ANTHROPIC_BASE_URL=<host>/ai-gateway/anthropic`
- `ANTHROPIC_CUSTOM_HEADERS`, which carries the Gateway token and
  `Databricks-Model-Provider-Service: <catalog>.<schema>.anthropichitesh`
- `claude mcp add --transport http lakeside-support <gateway MCP url> --header "Authorization: Bearer $tok"`
- the same line for `lakeside-skills`, the Skills MCP

Tokens from `databricks auth token` are short-lived (about 1 hour). Re-run the printed lines
just before going on stage.

## Demo prompt

> Use lakeside-support: what's the status of order 10423, and what's the customer's email?

Expected: the order facts (DELIVERED_DAMAGED, 1 day late, PREMIUM) and the email as `***masked***`.
This was verified on 2026-12-05 with the Python MCP client through the Gateway URL.

## Gotchas found while building

- UC connections for MCP services are **schema-level**. Create them with
  `connections create --parent schemas/<cat>.<schema>` and a bare name. A dotted name is
  rejected, and so is `is_mcp_connection` ("not supported on schema-level connections").
- `mcp` 2.x removed `FastMCP`. The bridge pins `mcp>=1.30,<2`.
