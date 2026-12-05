# Lakeside Outfitters — governed support agent on Databricks

Demo for a Databricks User Group: a retail customer-support agent built and deployed with the
**Agent Bricks CLI**, governed end-to-end by **Unity Gateway** (models, MCP services, skills,
PII guardrails, tool policies, budgets, rate limits, agent registry), observed with **MLflow
Tracing**, called over MCP from **Claude Code**, and re-hosted with **Omnigent**.

All data is synthetic; "Lakeside Outfitters" is fictional.

## Quick start

```bash
cp config.example.toml config.local.toml   # fill in your workspace values
uv sync
uv run pytest            # offline unit tests
uv run pytest -m live    # workspace tests
uv run python -m scripts.setup
```

See `docs/runbook.md` for the stage script and `docs/superpowers/specs/` for the design.
