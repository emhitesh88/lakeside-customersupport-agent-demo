# Budget "Lakeside agents" (account console, created by hand)

Unity Gateway budgets are **account** objects. There is no workspace API for them, so this one is
created once in the UI by an account admin. Everything around it is scripted:

```powershell
uv run python -m gateway.budget prepare   # tags the model service project=lakeside, creates group lakeside_agent_runtime (agent app SP), writes gateway/budget.json
uv run python -m gateway.budget exhaust   # burns the Seasonal Associate's daily budget so the block is visible
```

## Why the limits look "inverted"

Per-user **overrides can only be higher** than the default per-user threshold. So the tiny Seasonal
limit is the *default*, and the Care Leads and the agent runtime get higher overrides. The budget is
filtered by the resource tag `project=lakeside`, so it only covers `lakeside_support_claude`. Other
model services in the workspace and other users' work are not affected.

## Clicks (account console)

1. Account console → **Usage** → **Budgets** tab → **Create budget**.
   (From the workspace: Unity Gateway → model service `lakeside_support_claude` → **Budgets** → **Manage Budgets**.)
2. **Name**: `Lakeside agents`.
3. **Definitions**
   - **Workspaces**: select this demo workspace.
   - **Resource types**: **Unity Gateway**. This cannot be changed later.
   - **Resource tags**: `project` = `lakeside`.
4. **Add threshold** (shared): Monthly `100`, **Send email** → your address → **Add**.
5. **Groups and users**
   - **Add default threshold** → **Daily threshold** → **Add default** → `0.05` → **Save**.
   - **Add group or user** → `lakeside_care_leads` → **Daily threshold** → **Add override** → `20` → **Save**.
   - **Add group or user** → `lakeside_agent_runtime` → **Daily threshold** → **Add override** → `50` → **Save**.
   - **Edit actions** → **Daily**: tick **Block usage** (and optionally **Send email**) → **Save**.
6. **Create**.

## Demo beat

- Before the talk, run `uv run python -m gateway.budget exhaust`. It stops when the Seasonal
  service principal is blocked; daily budgets reset at 00:00 UTC.
- On stage: show the budget in **Unity Gateway → Govern → Budgets**. As the Seasonal Associate, call
  the model service and get "budget exhausted". As the Care Lead, the same call still works.
- Caveat (from the docs): blocking is "enforced approximately", near real-time but not exact.
  Don't present it as a hard cap.
