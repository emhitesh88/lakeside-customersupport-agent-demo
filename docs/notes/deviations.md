# Deviations from the design

- **Schema name**: `hs_demo.lakesidecustomerservice` (renamed from `lakeside-customerservice` during the build).
- **Model**: primary destination is Databricks-hosted Claude **Haiku 5.5** (design said Haiku 4.5) — now hosted, matches the presenter's chosen model.
- **Store credit writes**: Unity Catalog functions cannot write tables, so `issue_store_credit` returns a credit reference (`SC-<order>-<cents>`) instead of inserting into `store_credits`. The governance boundary (`EXECUTE` on the function) is unchanged.
- **Policy search**: keyword-ranked SQL table function over `policy_chunks` instead of Vector Search (no endpoint wait on stage).
