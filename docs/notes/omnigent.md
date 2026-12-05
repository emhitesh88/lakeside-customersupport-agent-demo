# Act 5: Omnigent (status: config ready, live run blocked on Windows; slide in the deck)

[Omnigent](https://omnigent.ai) is Databricks' open-source meta-harness. It is a pip/uv package
(`omnigent`), not a workspace preview, so there is nothing to switch on in the workspace.

## What is in the repo

- `omnigent/support-ops.yaml.template` is the agent. It has the same governed pieces as `lakeside-support`:
  - **Model**: Unity Gateway model service `<catalog>.<schema>.lakeside_support_claude`, on the Anthropic surface.
  - **Tools**: Genie (`/api/2.0/mcp/genie/<space>`), UC functions MCP (`/api/2.0/mcp/functions/<cat>/<schema>`),
    and the read-only Skills MCP (`/ai-gateway/skills/?schema=...`, filtered to list/load/get).
  - **Omnigent policy** `no_big_credit`: a CEL rule that DENYs `issue_store_credit` when `amount > 200`.
    It sits on top of the platform rules (UC grants, agent HITL above $150, Gateway policies).
- `uv run python -m scripts.omnigent_run "<question>" [--harness codex]` renders
  `omnigent/support-ops.yaml` (git-ignored) from config and runs it headlessly. Swapping the harness
  changes exactly one line, `harness: claude-sdk` to `harness: codex`. `tests/test_omnigent.py` checks this.

## Verified

- Install: `uv tool install --python 3.12 "omnigent[databricks]"` (0.24.0). On Windows only `omnigent run`
  with the SDK harnesses works; the tmux wrappers are POSIX-only.
- The Gateway's Anthropic surface (`<host>/ai-gateway/anthropic/v1/messages`) accepts the model service's
  three-part name with a Bearer token: HTTP 200.
- Rendered config loads; the model name and the MCP URLs resolve correctly.
- CEL handler is `omnigent.policies.builtins.cel.cel_policy`. The docs' `...builtins.safety.cel_policy` is
  rejected as "not a registered policy handler". The expression must return a map
  `{"result": "DENY"|"ASK"|"ALLOW", "reason": ...}`; a bare bool abstains.

## Blocker (Windows, 2026-12-05)

With `auth: {type: databricks, profile: DEFAULT}` and `databricks_profile: DEFAULT` on the MCP tools,
every request Omnigent makes gets **HTTP 401**:
- the model call: Claude Code reports "apiKeyHelper script is failing";
- all three MCP servers.

The same profile works from the Databricks CLI and from Python, and `databricks auth token -p DEFAULT`
works in Git Bash. The runner log also shows "trusted ucode executable is unavailable". The cause looks
like Omnigent's token minting on Windows; it was not root-caused. Two things were tried and rejected:
- `${VAR}` expansion: a local `omnigent run` does not expand it, so the template is rendered instead.
- writing a raw short-lived token into the rendered file: not done, because a credential would sit on disk.

## Options to run it live

1. Run it from WSL or a Mac (POSIX token helper), with the same `config.local.toml` and profile.
2. Use a workspace-hosted Omnigent server (`omnigent login <workspace-url>/omnigent`) if one is available.
3. Keep Act 5 as the slide: the same YAML with one changed line, and a policy that doesn't care which harness runs.
