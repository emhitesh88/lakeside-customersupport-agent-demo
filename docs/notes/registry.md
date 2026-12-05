# Agent registry (Unity Gateway)

- UI path: **Unity Gateway → Agent registry** (`/ml/ai-gateway/agents`).
- `agentbricks deploy lakeside-support` registers the deployed agent automatically as
  `agent-bricks-lakeside-support`, type **Custom Agent**, location **Workspace**, owner = the deploying user.
  No manual registration step and no CLI is needed.
- Demo beat: open the registry, filter by Owner, click the agent to show its tools (Genie space,
  UC functions, Skills MCP), model service `lakeside_support_claude`, memory/session stores and traces.
- Screenshot for the deck is taken live (not committed: it shows the owner's email).
