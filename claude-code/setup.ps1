# Prints (does NOT run) the commands that point YOUR Claude Code at Unity Gateway:
#   - model traffic -> your Claude subscription via model provider service anthropichitesh (relayed auth)
#   - MCP: the lakeside-support agent (Gateway MCP service) and the governed Skills MCP
# Usage: powershell -ExecutionPolicy Bypass -File claude-code/setup.ps1     (from the repo root; reads config.local.toml)
$ErrorActionPreference = "Stop"
$cfg = uv run python -c "from lakeside.config import load_config as l; c=l(); print(c.host.rstrip('/')); print(c.catalog + '.' + c.schema); print(c.profile)"
$hostUrl, $schema, $profile = $cfg -split "`r?`n"
$provider = "$schema.anthropichitesh"
$agentMcp = "$hostUrl/ai-gateway/mcp-services/$schema.lakeside_support_agent"
$skillsMcp = "$hostUrl/ai-gateway/skills/?schema=$schema"

Write-Host "`n# 1) Get a Databricks token for this shell (expires in ~1h)" -ForegroundColor Cyan
Write-Host "`$tok = (databricks auth token -p $profile | ConvertFrom-Json).access_token"

Write-Host "`n# 2) Route Claude Code's model calls through Unity Gateway to your subscription" -ForegroundColor Cyan
Write-Host "`$env:ANTHROPIC_BASE_URL = '$hostUrl/ai-gateway/anthropic'"
Write-Host "`$env:ANTHROPIC_CUSTOM_HEADERS = ""X-Databricks-AI-Gateway-Token: Bearer `$tok``nDatabricks-Model-Provider-Service: $provider"""

Write-Host "`n# 3) Add the Lakeside agent and the governed skills as MCP servers" -ForegroundColor Cyan
Write-Host "claude mcp add --transport http lakeside-support '$agentMcp' --header ""Authorization: Bearer `$tok"""
Write-Host "claude mcp add --transport http lakeside-skills '$skillsMcp' --header ""Authorization: Bearer `$tok"""

Write-Host "`n# 4) Start Claude Code, check /mcp, then ask:" -ForegroundColor Cyan
Write-Host "claude"
Write-Host "#   Ask the Lakeside support agent which open orders are delayed more than 5 days and draft an apology email for each."
Write-Host "`n# Undo: claude mcp remove lakeside-support; claude mcp remove lakeside-skills; Remove-Item Env:ANTHROPIC_BASE_URL, Env:ANTHROPIC_CUSTOM_HEADERS`n"
