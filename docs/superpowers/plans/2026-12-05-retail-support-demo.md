# Lakeside Retail Support Agent Demo — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a fully pre-built, resettable Databricks demo: the `lakeside-support` Agent Bricks CLI agent, governed end-to-end by Unity Gateway, traced with MLflow, callable over MCP from Claude Code, plus Omnigent, runbook and deck.

**Architecture:** Local repo `omniagent/` holds generators, JSON payloads, the agentbricks project and Python scripts that drive the Databricks CLI (`--profile DEFAULT`). All UC objects live in `hs_demo.lakesidecustomerservice`. Scripts are idempotent so `setup` / `reset` / `teardown` / `preflight` can rerun safely.

**Tech Stack:** Databricks CLI 1.30.0, `databricks-agentbricks` (uv tool), Python 3.13 + uv, pandas, Faker, reportlab, pytest, OpenAI Python SDK (Gateway calls), MLflow 3.

**Spec:** `docs/superpowers/specs/2026-12-05-retail-support-demo-design.md`

## Global Constraints

- Workspace `<workspace-host>` (from config.local.toml), CLI profile `DEFAULT`, always passed explicitly.
- Catalog `hs_demo`, schema `lakesidecustomerservice` — always back-quoted in SQL: ``hs_demo.`lakesidecustomerservice` ``; UC resource names use it unquoted (`schemas/hs_demo.lakesidecustomerservice`).
- Names (verbatim): agent `lakeside-support`, app `agent-bricks-lakeside-support`, model service `lakeside_support_claude`, inference-table prefix `lakeside_support_claude`, MCP service `lakeside_support_agent`, MCP tool `ask_lakeside_support(question)`, skill `refund_policy`, groups `lakeside_care_leads` / `lakeside_seasonal_associates`, SP `lakeside-seasonal-associate`, Genie space "Lakeside Orders", existing provider `anthropichitesh`, budget "Lakeside agents", tag `project=lakeside`.
- Customer tiers exactly `STANDARD` / `PREMIUM`. Hero order `10423` (PREMIUM, Jordan Ellis, 4-person tent, delivered damaged, `preferred_remedy` NULL); order `10587` (STANDARD, delayed).
- Rate limits: default user 30 req/min; group `lakeside_seasonal_associates` 3 req/min. Tool ASK threshold: store credit > $150.
- Agent framework: OpenAI Agents SDK (`agentbricks init --framework openai`). Agent model: `hs_demo.lakesidecustomerservice.lakeside_support_claude` (never `hitesh-haiku55`).
- Public repo: no workspace URL, emails, SP app IDs, tokens or IDs committed; they live in git-ignored `config.local.toml`.
- Do not modify or delete Hitesh's existing `hitesh-haiku55` model service or `anthropichitesh` provider.
- Use Databricks CLI for resource lifecycle; Python only for inference/data.
- Deadline: complete by EOD CET 2026-12-05.
- **Unit tests (Hitesh, 5 Dec):** every Python module in `lakeside/`, `data/`, `gateway/`, `scripts/`, `mcp/` and the agent's own tool/prompt code gets offline unit tests that run without a workspace — CLI/SDK calls mocked at `lakeside.dbx.cli` / `lakeside.dbx.sql` / the HTTP client — asserting payloads, names, idempotency branches and parsing. `uv run pytest -m "not live"` must pass in < 60 s with no network; workspace tests are marked `@pytest.mark.live`. A GitHub Actions workflow `.github/workflows/tests.yml` runs the offline suite on push.
- Repo: public `github.com/emhitesh88/lakeside-customersupport-agent-demo` (MIT); push only after `test_no_secrets_in_repo` passes.

## Review Focus

1. **Rerunning any script** (setup twice, reset mid-rehearsal) must not create duplicates or fail on "already exists" — every create is get-then-create/update. Test: `test_idempotent_*` per script task (Task 15 runs setup twice).
2. **Hyphenated schema name** in SQL, URLs (managed MCP paths) and `agent.toml` — one unquoted SQL reference breaks a whole act. Test: Task 1 `test_fqn_quoting`; Task 15 preflight runs every demo SQL.
3. **Seasonal Associate identity** actually reaching tools as the SP (not the app's identity) — otherwise masks/denials silently pass. Test: Task 11 asserts masked email and denied credit for the SP.
4. **Beta API shape drift** between today and 10 Dec — preflight must fail loudly naming the broken capability, not mid-demo. Test: Task 15 `preflight` exit code ≠ 0 with capability name.
5. **Secrets/IDs leaking into the public repo** via generated files, logs, or `agent.toml`. Test: Task 15 `test_no_secrets_in_repo` greps tracked files for the workspace host, the user email, `dapi`, GUIDs from config.

---

### Task 0: Repo scaffold and config

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `config.example.toml`, `config.local.toml` (git-ignored), `lakeside/config.py`, `lakeside/dbx.py`, `tests/test_config.py`, `README.md`

**Interfaces:**
- Produces: `lakeside.config.load_config(path="config.local.toml") -> Config` (frozen dataclass: `host, profile, catalog, schema, warehouse_id, sp_name, sp_app_id | None, care_group, seasonal_group, user_email`); `Config.fqn(obj: str) -> str` returns ``hs_demo.`lakesidecustomerservice`.obj``; `Config.uc_name(obj) -> str` returns `hs_demo.lakesidecustomerservice.obj`.
- Produces: `lakeside.dbx.cli(*args, json_body: dict | None = None) -> dict | list | str` (runs `databricks … --profile <profile> -o json`, raises `CliError(stderr)`); `lakeside.dbx.sql(statement: str) -> list[dict]` (via `databricks experimental aitools tools query`); `lakeside.dbx.exists(fn) -> bool` (True unless `RESOURCE_DOES_NOT_EXIST`/`NOT_FOUND`).

- [ ] **Step 1:** `git init`; `uv init --package` style `pyproject.toml` with deps pandas, faker, reportlab, openai, mlflow[databricks]>=3, pytest, tomli-w.
- [ ] **Step 2: Failing tests** — `test_fqn_quoting`: `cfg.fqn("orders") == "hs_demo.`lakesidecustomerservice`.orders"`; `test_uc_name`: `cfg.uc_name("x") == "hs_demo.lakesidecustomerservice.x"`; `test_missing_config_raises` (FileNotFoundError mentions `config.example.toml`).
- [ ] **Step 3:** Implement `config.py`, `dbx.py`; fill `config.local.toml` from live values (warehouse `<warehouse-id>`, user email, host).
- [ ] **Step 4:** `uv run pytest tests/test_config.py -v` → PASS; `uv run python -c "from lakeside.dbx import cli; print(cli('current-user','me')['userName'])"` prints the user.
- [ ] **Step 5:** Commit `chore: scaffold repo and config`.

### Task 1: Synthetic data + policy documents

**Files:**
- Create: `data/generate.py`, `data/policy_text.py`, `data/policy_docs.py`, `data/load.py`, `tests/test_generate.py`

**Interfaces:**
- Produces: `generate(seed: int = 42) -> dict[str, pandas.DataFrame]` keys `customers, products, orders, order_items, shipments, returns, store_credits`.
- Produces: `policy_text.POLICIES: dict[str, str]` (Returns & Refunds, Shipping & Delays, Warranty, Premium Membership, Store Credit Terms) and `policy_text.REMEDY_RULES: str` (single source reused by the skill in Task 6). Rules: damaged on arrival → free replacement or 100% store credit (or refund on request); PREMIUM adds 10% goodwill credit; shipment > 5 days late → 15% store credit; store credit > $150 requires lead approval.
- Produces: `load(cfg) -> None` — writes parquet to volume `raw`, PDFs to volume `policy_docs`, `CREATE OR REPLACE TABLE` each table from `read_files`, plus table `policy_chunks(doc STRING, chunk_id INT, text STRING)`.

- [ ] **Step 1: Failing tests** — `test_tiers_only_standard_premium`; `test_hero_10423` (customer "Jordan Ellis", tier PREMIUM, product category "Tents", shipment status `DELIVERED_DAMAGED`, `preferred_remedy` is null); `test_hero_10587` (STANDARD, actual − promised ≥ 6 days); `test_sizes` (customers ≈ 2000, products ≈ 150, orders 19k–21k); `test_deterministic` (same seed → equal frames); `test_fk_integrity` (all order customer_ids exist).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement with Faker(seed); emails use `example.com`/`example.net` only; phones `+1-555-01xx` style.
- [ ] **Step 4:** pytest PASS; `uv run python -m data.load` then `SELECT tier, count(*) FROM hs_demo.`lakesidecustomerservice`.customers GROUP BY tier` returns only STANDARD, PREMIUM.
- [ ] **Step 5:** Commit `feat: synthetic retail data and policy docs`.

### Task 2: Identities, groups, grants, column masks

**Files:**
- Create: `gateway/identity.py`, `gateway/sql/masks.sql`, `gateway/sql/grants.sql`, `tests/test_identity_live.py` (marked `live`)

**Interfaces:**
- Consumes: Task 0 `cli`, `sql`, Task 1 tables.
- Produces: `ensure_identities(cfg) -> str` (creates groups, SP `lakeside-seasonal-associate`, adds Hitesh to `lakeside_care_leads` and SP to `lakeside_seasonal_associates`, creates an OAuth secret for the SP stored in a git-ignored `.secrets/seasonal.json`, writes `sp_app_id` into `config.local.toml`; returns app id). Masking function `mask_contact(v STRING) RETURNS STRING` = `CASE WHEN is_account_group_member('lakeside_care_leads') THEN v ELSE '***masked***' END`, applied to `customers.email`, `customers.phone`. Grants: both groups `USE CATALOG/USE SCHEMA/SELECT` on schema; SP gets "Workspace access" + "Databricks SQL access" entitlements and `CAN_USE` on warehouse.
- Produces: second CLI profile `lakeside-seasonal` (M2M, client id/secret) in `~/.databrickscfg` — used by Task 11.

- [ ] **Step 1: Live test** `test_masks`: as `DEFAULT`, `SELECT email FROM customers WHERE customer_id = <hero>` not `***masked***`; as profile `lakeside-seasonal` it equals `***masked***`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement (get-then-create everywhere). **Step 4:** `uv run pytest -m live tests/test_identity_live.py` PASS. **Step 5:** Commit.

### Task 3: Model service `lakeside_support_claude`

**Files:**
- Create: `gateway/model_service.json`, `gateway/model_service.py`, `tests/test_model_service_live.py`

**Interfaces:**
- Produces: `ensure_model_service(cfg) -> dict`. Payload: primary `DESTINATION_TYPE_PAY_PER_TOKEN_FOUNDATION_MODEL` → Databricks Claude Haiku 4.5 (resolve exact `models/system.ai.…` name via `list-model-services --parent schemas/system.ai`; do not guess), fallback → Claude Sonnet 5.5 model; `rate_limits`: `RATE_LIMIT_KEY_USER_DEFAULT` 30/min, `RATE_LIMIT_KEY_USER_GROUP` principal `lakeside_seasonal_associates` 3/min; `inference_table` parent `schemas/hs_demo.lakesidecustomerservice`, prefix `lakeside_support_claude`; tag `project=lakeside` (verify tag mechanism; UC tags via `ALTER … SET TAGS` if not in payload). Grants `EXECUTE` to both groups.
- Produces: `lakeside.gw.client(profile) -> openai.OpenAI` with base `<host>/ai-gateway/mlflow/v1`, token from `databricks auth token --profile`.

- [ ] **Step 1: Live tests** — `test_responds` (responses.create model `hs_demo.lakesidecustomerservice.lakeside_support_claude` returns non-empty `output_text`); `test_seasonal_rate_limit` (5 rapid calls as `lakeside-seasonal` → at least one 429).
- [ ] **Steps 2–4:** FAIL → implement → PASS.
- [ ] **Step 4b: Visible fallback** — `set_fallback_demo(cfg, on: bool)` temporarily points the primary destination at a model the service can't serve (e.g. a provisioned-throughput endpoint that is scaled to zero, or an invalid target) so requests land on the Sonnet fallback; verify one trace shows the fallback destination, then restore. If no safe method exists, capture one fallback trace during build and bookmark it for the stage.
- [ ] **Step 5:** Commit.

### Task 4: Genie space "Lakeside Orders"

**Files:** Create `gateway/genie.py`, `gateway/genie_instructions.md`, `tests/test_genie_live.py`

**Interfaces:**
- Produces: `ensure_genie_space(cfg) -> str` (space_id saved to `config.local.toml` key `genie_space_id`) over customers, orders, order_items, products, shipments, returns, store_credits; instructions explain tiers, shipment statuses, "late = actual_delivery > promised_delivery"; 5 sample questions incl. "Where is order 10423?". Grants CAN_RUN to both groups.

- [ ] **Step 1: Live test** `test_order_status`: Genie conversation "What is the shipment status of order 10423?" answer mentions damaged. **Steps 2–5** as usual.

### Task 5: Policy search + store-credit tool

**Files:** Create `gateway/sql/functions.sql`, `gateway/tools.py`, `tests/test_tools_live.py`

**Interfaces:**
- Produces UC functions in the schema:
  - `search_policies(query STRING) RETURNS TABLE(doc STRING, text STRING)` — top 3 `policy_chunks` by keyword score (SQL, no Vector Search endpoint needed; builder may upgrade to Vector Search only if an endpoint already exists and syncs < 2 min).
  - `issue_store_credit(order_id BIGINT, amount DECIMAL(10,2), reason STRING) RETURNS STRING` — SQL function returning `concat('SC-', order_id, '-', cast(amount*100 AS INT))` plus a confirmation sentence. UC functions can't write tables, so it does not insert rows; `store_credits` holds seeded history only (deviation from spec §6.1, recorded in `docs/notes/deviations.md`). The governance boundary is `EXECUTE` on this function.
- Grants: `EXECUTE` on `search_policies` to both groups; `EXECUTE` on `issue_store_credit` to `lakeside_care_leads` only.
- Managed MCP URLs: `<host>/api/2.0/mcp/functions/hs_demo/lakesidecustomerservice` (verify hyphen works; if not, note and use `agent.toml` `uc_function` kind for `search_policies` and keep MCP for `issue_store_credit`).

- [ ] **Step 1: Live tests** — `test_search_policies` (query "damaged" returns Returns & Refunds chunk); `test_credit_denied_for_seasonal` (as `lakeside-seasonal`, calling `issue_store_credit` → PERMISSION_DENIED). **Steps 2–5.**

### Task 6: UC skill `refund_policy`

**Files:** Create `skills/refund_policy/SKILL.md` (frontmatter `name: refund_policy`, `description: …`; body = `policy_text.REMEDY_RULES` rendered), `gateway/skill.py`, `tests/test_skill.py`

**Interfaces:**
- Produces: `ensure_skill(cfg)` → `ai-gateway create-skill schemas/hs_demo.lakesidecustomerservice refund_policy` → Files API PUT `/api/2.0/fs/files/Skills/hs_demo/lakesidecustomerservice/refund_policy/SKILL.md` → `finalize-skill`; grant to both groups. Skills MCP URL `<host>/ai-gateway/skills/?schema=hs_demo.lakesidecustomerservice`.

- [ ] **Step 1: Test** `test_skill_matches_rules` (SKILL.md body contains every rule line from `REMEDY_RULES`); live `test_skill_finalized` (`get-skill` shows bundle_name `refund_policy`). **Steps 2–5.**

### Task 7: The `lakeside-support` agent

**Files:**
- Create: `agents/lakeside-support/` via `uvx --from databricks-agentbricks agentbricks init --framework openai lakeside-support`; Modify: `agent/agent.py` (MODEL, instructions, tool wiring), `agent.toml`; Create `agents/lakeside-support/prompts/system.md`, `tests/test_agent_live.py`

**Interfaces:**
- Consumes: Tasks 3–6 names.
- `agent.toml` `[[tools]]`: Genie (`kind = "genie_agent"`, `space_id` read from config at deploy time — keep the literal ID out of git by templating `agent.toml` from `agent.toml.tmpl` in `scripts/render_agent_toml.py`), UC-functions MCP (`auth = "user"`), Skills MCP if supported (else inline `REMEDY_RULES` into the prompt), memory + session stores, tracing experiment.
- System prompt (fixed copy): Lakeside Outfitters support copilot; always verify order facts via Genie before proposing a remedy; apply refund_policy rules and cite the policy doc; save stated customer preferences to memory and check memory for the customer before proposing a remedy; confirm with the user before calling `issue_store_credit`; never reveal masked data.
- Deploy: `agentbricks deploy lakeside-support` → `agentbricks deployments wait agent-bricks-lakeside-support` exit 0.

- [ ] **Step 1: Live tests** against the deployed app (Care Lead token): `test_order_status_mentions_damaged`; `test_remedy_cites_policy` (answer contains "Returns" or "Refund" policy name and "replacement" or "store credit"); `test_memory_recall` (session A: "Jordan Ellis always prefers store credit"; new session B: "What remedy for order 10423?" → contains "store credit"); `test_credit_over_150_needs_approval` (after Task 10 policy; mark xfail until then).
- [ ] **Step 2:** `agentbricks dev` local smoke; **Step 3:** deploy; **Step 4:** tests PASS; **Step 5:** Commit (rendered `agent.toml` git-ignored).

### Task 8: Tracing, judge, monitoring

**Files:** Create `quality/eval_set.jsonl` (10 questions + expected facts), `quality/judge.py`, `tests/test_quality_live.py`

**Interfaces:**
- Produces: `register_judge(cfg)` — MLflow LLM-judge scorer `policy_adherence` (guideline: "remedy matches Lakeside refund_policy rules and cites a policy document"), registered for production monitoring on the agent's experiment at sample rate 1.0; `run_eval(cfg) -> dict` returns pass rate.
- [ ] **Step 1: Live test** `test_trace_has_spans`: latest trace for the damaged-tent question contains spans for Genie, a model call to `lakeside_support_claude`, and memory lookup; `test_eval_pass_rate >= 0.8`. **Steps 2–5.**

### Task 9: Agent registry

**Files:** Create `gateway/registry.py`, `docs/notes/registry.md`

- [ ] **Step 1:** Find the registry in the UI (Unity Gateway → Agents) with the built-in browser; record path and whether `agentbricks deploy` registered `agent-bricks-lakeside-support` (`AGENT_SERVICE`). If manual registration is needed, implement `ensure_registered(cfg)` via whatever CLI/API the UI uses (capture from network requests).
- [ ] **Step 2: Verify:** agent visible with owner Hitesh; screenshot saved to `docs/notes/registry.png` for the deck. **Step 3:** Commit.

### Task 10: Service policies (PII, jailbreak, tool ASK)

**Files:** Create `gateway/policies.py`, `gateway/sql/policy_credit_ask.sql`, `tests/test_policies_live.py`

**Interfaces:**
- Produces on model service `lakeside_support_claude`: Sensitive Data Detection — **Mask** `class.email_address`, `class.phone_number` (Output); **Deny** `class.credit_card` (Input); built-in `system.ai.block_jailbreak`.
- Produces on the UC-functions MCP service: custom SQL policy function `policy_credit_ask(event VARIANT) RETURNS VARIANT` → `ASK` with reason "Store credit above $150 needs lead approval" when `event:context.tool.name` = `issue_store_credit` and amount argument > 150; else `ALLOW`.
- Mechanism: try `databricks policies create-policy … POLICY_TYPE_SERVICE` first; if the payload shape can't be determined from `--help`, configure in the UI via built-in browser and record exact clicks in the runbook. Requires preview "Unity Gateway Service Policies" — check first, stop and tell Hitesh if off.
- [ ] **Step 1: Live tests** — `test_pii_masked_in_output` (prompt the model service to repeat `jane@example.com` → output contains `[EMAIL_ADDRESS]` or masked token, not the address); `test_credit_card_denied` (input with `4111 1111 1111 1111` → response carries `databricks_service_policy` deny); `test_jailbreak_blocked`; un-xfail Task 7 `test_credit_over_150_needs_approval`. **Steps 2–5.**

### Task 11: Seasonal Associate flows

**Files:** Create `scripts/ask_as_seasonal.py`, `tests/test_seasonal_live.py`

**Interfaces:**
- Produces: `ask_as_seasonal(question: str, session: str | None = None) -> str` calling the deployed agent with profile `lakeside-seasonal` token; CLI `uv run python scripts/ask_as_seasonal.py "<question>"` prints the answer in a readable box for the stage. If the SP can't call the agent with `auth = "user"` tools (`MCP_USER_AUTH_REQUIRED`), fall back to the design's documented alternative and note it in the runbook.
- [ ] **Step 1: Live tests** — `test_seasonal_sees_masked_contact`; `test_seasonal_credit_refused`; `test_seasonal_burst_429`. **Steps 2–5.**

### Task 12: Budget "Lakeside agents"

**Files:** Create `gateway/budget.json`, `gateway/budget.py`, `docs/notes/budget.md`

**Interfaces:**
- Produces: budget scoped to Unity Gateway spend with tag `project=lakeside`, include external model spend if the preview is on; per-user daily threshold $5 (send email to Hitesh); override for SP `lakeside-seasonal-associate` at $0.05/day with **Block usage**. Prefer `databricks account budgets`; if account admin is unavailable, create via Unity Gateway → Govern → Budgets UI as workspace admin and document clicks.
- `exhaust_seasonal_budget(cfg)` — loops Seasonal calls until budget blocks (max 200 calls / 10 min), used by reset.
- [ ] **Step 1: Verify** after exhaust, a Seasonal call returns the budget-block error; Care Lead calls still succeed. **Step 2:** Commit.

### Task 13: Agent over MCP + Claude Code

**Files:** Create `mcp/` (only if no native MCP), `gateway/mcp_service.py`, `claude-code/settings.example.json`, `claude-code/setup.ps1`, `docs/notes/claude-code.md`

**Interfaces:**
- Produces: MCP endpoint exposing `ask_lakeside_support(question: str) -> str`. Check Agent Runtime docs/app for a native `/mcp` route first; else Databricks App `lakeside-support-mcp` (FastMCP, streamable HTTP) forwarding to the agent with the caller's token (on-behalf-of user auth).
- UC HTTP connection `lakeside_support_agent_conn` → Unity Gateway MCP service `lakeside_support_agent` (`include_tool_selectors: ["ask_lakeside_support"]`); grant `EXECUTE` to `lakeside_care_leads`.
- `claude-code/setup.ps1`: prints (does not run) the `ug claude --provider hs_demo.lakesidecustomerservice.anthropichitesh` / env-var setup and `claude mcp add --transport http lakeside-support <host>/…` + Skills MCP add commands, reading host from config. Hitesh runs them himself.
- [ ] **Step 1: Verify** in a fresh Claude Code session started via the script: `/mcp` lists `lakeside-support` and the skills server; prompt "Ask the Lakeside support agent which orders are delayed more than 5 days" returns a list incl. 10587; Gateway usage shows the call under `anthropichitesh` and `lakeside_support_agent`. **Step 2:** Commit.

### Task 14: Usage & cost dashboard

**Files:** Create `dashboards/lakeside_governance.lvdash.json`, `dashboards/deploy.py`

- Produces AI/BI dashboard "Lakeside Agent Governance": tokens & requests by caller (inference table `lakeside_support_claude_payload`), cost by model service (system billing usage, tag `project=lakeside`), 429 and policy-denial counts, budget status. Published, warehouse `<warehouse-id>`.
- [ ] **Step 1: Verify** all widgets render non-empty after Tasks 7–12 traffic. **Step 2:** Commit.

### Task 15: setup / reset / teardown / preflight scripts

**Files:** Create `scripts/setup.py`, `scripts/reset.py`, `scripts/teardown.py`, `scripts/preflight.py`, `tests/test_scripts.py`, `tests/test_no_secrets.py`

**Interfaces:**
- `setup` = Tasks 1–14 `ensure_*` in build order. `reset` = restore rate limits and grants (re-grant anything revoked on stage), clear agent sessions & memory, re-plant Jordan Ellis preference (session as Care Lead), delete demo `store_credits` rows, `exhaust_seasonal_budget`, warm warehouse/app, run every runbook question once. `teardown` = delete app, stores, MCP/model services created here, skill, Genie space, budget, SP, groups, tables, volumes — **never** `hitesh-haiku55`, `anthropichitesh` or the schema itself; prints the list and requires `--yes`. `preflight` = checks each capability (CLI version, previews, model service responds, Genie, tools, skill, policies, budget block, app healthy, MCP, Omnigent) and exits non-zero naming the first failure.
- [ ] **Step 1: Tests** — `test_idempotent_setup` (live: run setup twice, second run makes no creates); `test_teardown_protects_existing` (dry-run list excludes protected names); `test_no_secrets_in_repo` (tracked files contain none of host, user email, `dapi`, `sp_app_id`, `genie_space_id`). **Steps 2–5.**

### Task 16: Omnigent act (last, gated)

**Files:** Create `omnigent/support-ops.yaml`, `omnigent/policies/no_big_credit.cel`, `docs/notes/omnigent.md`

- [ ] **Step 1:** Check the Omnigent preview is on; if not, stop this task and tell Hitesh (Act 5 becomes a slide).
- [ ] **Step 2:** Write YAML: harness Claude Code, model `hs_demo.lakesidecustomerservice.lakeside_support_claude`, tools Genie + UC-functions MCP + Skills MCP (`refund_policy`), CEL policy denying `issue_store_credit` amount > 200. Read omnigent.ai docs for exact schema.
- [ ] **Step 3: Verify:** run "Which delayed orders qualify for the 15% credit?" → correct list; change harness line to Codex → rerun works; trace visible. **Step 4:** Commit.

### Task 17: Runbook

**Files:** Create `docs/runbook.md`

- Contents: pre-show checklist (T-60 `reset`, T-15 `preflight`, browser tabs to open in order, hotspot), then per act: exact question text to paste, where to click, what to point at, expected answer, the fallback if it fails (slide signpost / backup video). Timing per run of show (spec §7). Placeholders instead of identities.
- [ ] **Verify:** a full rehearsal following only the runbook succeeds end to end. Commit.

### Task 18: Slide deck

- Claude Slides artifact (guide intent `slides`), slides exactly per spec §8 (four "why a standard agent platform" slides first), architecture diagram, act signposts with registry/budget screenshots, QR to the public repo URL (ask Hitesh for the GitHub URL before generating the QR).
- [ ] **Verify:** Hitesh reviews deck link; export to .pptx works.

---

## Execution notes

- Every live step uses `--profile DEFAULT` except Seasonal flows (`lakeside-seasonal`).
- If a Beta command's shape differs from this plan, follow the installed CLI `--help` and record the deviation in `docs/notes/`.
- Stop and ask Hitesh when a needed preview is off, an account-admin action is required, or something would touch his existing provider/model service.
