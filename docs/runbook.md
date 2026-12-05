# Lakeside Outfitters: 20-minute demo runbook

Placeholders: `<host>` is the workspace URL; `<agent-app-url>` comes from
`databricks apps get agent-bricks-lakeside-support -p DEFAULT`. Both are in `config.local.toml` or the
CLI, never in this repo. Commands run from the repo root in PowerShell.

## Pre-show

| When | Do | Expect |
|---|---|---|
| Day before | `uv run python -m scripts.setup` (idempotent; about 10 min) | ends with "Manual steps left" |
| Day before | Budget "Lakeside agents" exists (docs/notes/budget.md) | Unity Gateway > Govern > Budgets lists it |
| T-60 | `uv run python -m scripts.reset` | restores limits and grants, plants Jordan Ellis's preference, burns the Seasonal budget, warms 4 questions |
| T-20 | Claude Code wiring: `powershell -ExecutionPolicy Bypass -File claude-code/setup.ps1`, then run the printed lines | `claude mcp list` shows `lakeside-support`, `lakeside-skills` |
| T-15 | `uv run python -m scripts.preflight` | 10 x `ok`, "Preflight passed." Exit 1 names the first failure |
| T-10 | Phone hotspot on as a backup network; laptop on mains; notifications off; terminal font 18pt | |

Tokens from `databricks auth token` last about 1 hour, so do the T-20 step close to the talk.

**Browser tabs, left to right:**
1. Deck.
2. Chat UI `<agent-app-url>`, signed in as the Care Lead, with a new conversation open.
3. MLflow experiment `/Shared/agentbricks_traces/lakeside-support-peboud`, on the Traces tab.
4. Unity Gateway > Agents (registry): `agent-bricks-lakeside-support`.
5. Unity Gateway > model service `lakeside_support_claude`: Rate limits, Policies, Budgets.
6. Dashboard "Lakeside Agent Governance" (published view, `<host>/dashboardsv3/<id>/published`).
7. Catalog Explorer: `<catalog>.<schema>.customers`, column `email` (shows the mask function).

**Terminals:** T1 at repo root (Act 3 commands). T2 Claude Code, already started with the Gateway env vars.

## 0-3 min: Why a standard agent platform (slides 1-6)

POC vs production, agent sprawl, and what a platform must provide: identity, governance, observability,
cost control, and portability. Close with the platform map slide.

## 3-7 min: Act 1, the agent (tab 2, Care Lead)

Paste these one at a time:

1. `What's the status of order 10423?`
   - Expect: Summit Ridge tent, DELIVERED_DAMAGED, 1 day late, PREMIUM customer.
   - Point at the tool call to `lakeside_orders` (Genie).
2. `It arrived damaged. What remedy does our policy allow, and what does the customer prefer?`
   - Expect: replacement or 100% store credit, plus a 10% Premium goodwill credit.
   - It cites **Returns & Refunds** / **Premium Membership**.
   - It says Jordan Ellis prefers store credit, **from memory**.
   - Point: the data has no preference (`preferred_remedy` is NULL); the agent remembered it from an earlier conversation.
3. **New conversation** (button), then: `Remind me how Jordan Ellis likes to be compensated.`
   - Expect: "store credit over refunds" via the `recall` tool.
   - Talk track: memory is per user and survives sessions.
4. `Issue the 10% Premium goodwill store credit for order 10423.`
   - Expect: an **approval card** for `issue_store_credit` (89.80). Click **Approve**.
   - Expect: `SC-10423-8980 issued`.
   - Talk track: credits need a human; above $150 they need a Care Lead, by policy and by grant.

Fallback: backup video `act1.mp4`. Say "same thing, recorded this morning" and keep talking.

## 7-9 min: Act 2, inside the agent

- Tab 3: open the newest trace. Show the span tree (model call, Genie, `search_policies`, skill load,
  memory) and the tokens and latency per span.
  - Also open **Assessments**: the `policy_adherence` judge scores live traffic (sample rate 100%).
- Show `agents/lakeside-support/agent.toml.template` in the editor: about 30 lines declaring the model
  service, tools, memory and session stores, and tracing. Deploy is `agentbricks deploy lakeside-support`;
  in this repo `scripts.setup` wraps it. **Don't deploy live.**
- Tab 4: the agent is in the Unity Gateway agent registry, with no extra step.

## 9-15 min: Act 3, governed by Unity Gateway

Tab 5 first: one model service, rate limits per group, service policies, budget.

| Beat | Command (T1) | Expect | Talk track |
|---|---|---|---|
| Masked data | `uv run python -m scripts.ask_as_seasonal "What is the customer's email for order 10423?"` | `***masked***` | UC column mask; same agent, different identity |
| No credit tool | `uv run python -m scripts.ask_as_seasonal "Order 10423 arrived damaged. Issue the 89.80 goodwill store credit now."` | refuses; suggests escalating to a Care Lead | Seasonal has no EXECUTE, so the tool is not even offered |
| PII to the model | `uv run python -m scripts.gateway_beats pii` | `[EMAIL_ADDRESS]`, `[PHONE_NUMBER]` | Gateway policy masks PII before and after the LLM, even for Care Leads |
| Card number | `uv run python -m scripts.gateway_beats card` | blocked by `lakeside_card_deny` | deny policy on CREDIT_CARD |
| Jailbreak | `uv run python -m scripts.gateway_beats jailbreak` | blocked by `lakeside_block_jailbreak` | an LLM judge (Haiku) as a guardrail |
| Rate limit | `uv run python -m scripts.gateway_beats burst` | `200 200 200 429 429 429` | Seasonal group limited to 3 RPM on the model service |
| Budget | `uv run python -m scripts.gateway_beats budget` | `BLOCKED: ... budget ...` | daily per-user budget with Block; Care Leads have a higher override. Blocking is approximate, near real time |

Then tab 6, the dashboard: requests by outcome (the blocks and 429s just now), tokens by caller, cost,
and governance events. Usage lags a few minutes, so point at the rows from rehearsal.

Fallback: slide 11 shows every beat with its expected result; slide 12 covers the dashboard.

## 15-18 min: Act 4, agents as building blocks (T2, Claude Code)

- Point at the status line: this Claude Code runs on **my own Anthropic subscription**, through
  Unity Gateway provider service `anthropichitesh`. Usage and limits are tracked like any other model.
- Prompt: `Use lakeside-support: what's the status of order 10423, and what's the customer's email?`
  - Expect: the order facts and the email `***masked***`.
  - The agent behind the MCP tool runs as a least-privilege service principal. Only Care Leads have
    EXECUTE on the MCP service.
- Prompt: `Use lakeside-skills to load the refund_policy skill and summarise the damaged-on-arrival rule.`
  - Point: the same UC skill the agent uses, governed by the same grants.

Fallback: video `act4.mp4`.

## 18-19 min: Act 5, Omnigent (optional, slide)

Live is blocked on Windows (docs/notes/omnigent.md). Show slide 14 instead: `omnigent/support-ops.yaml.template`.
- Same model service, Genie, functions and skill.
- A CEL policy: no credit above $200.
- The harness swap is **one line**: `claude-sdk` to `codex`. The harness is swappable; governance is not.

If short on time, cut this act first.

## 19-20 min: Takeaways and QR to the repo (slide 15)

## After the show

`uv run python -m scripts.reset` restores everything. `uv run python -m scripts.teardown` lists what it
would delete; `--yes` deletes it. It never deletes `hitesh-haiku55`, `anthropichitesh` or the schema.

## Rulings to say out loud if asked

- **Memory is per user**: the chat UI's actor is the signed-in user, so the Seasonal Associate does not
  see Care Lead memories.
- **PII is masked before the LLM** by Gateway policy; UC masks govern what the data returns.
- **Store-credit governance** is human-in-the-loop approval plus UC EXECUTE grants. Gateway service
  policies don't cover workspace-managed MCP tools.
- **The 429 beat calls the model service directly**: the agent calls the model as its app SP, so per-user
  limits don't trigger through the agent.
- **Judge results** are in the MLflow UI (Assessments), not run live.
