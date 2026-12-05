from gateway import tools
from tests.test_config import make_cfg


def test_search_policies_sql_reads_policy_chunks():
    s = tools.search_policies_sql(make_cfg())
    assert s.startswith("CREATE OR REPLACE FUNCTION hs_demo.`lakeside-customerservice`.search_policies(")
    assert "RETURNS TABLE" in s and "LIMIT 3" in s
    assert "hs_demo.`lakeside-customerservice`.policy_chunks" in s
    assert "COMMENT" in s


def test_issue_store_credit_sql_returns_reference():
    s = tools.issue_store_credit_sql(make_cfg())
    assert s.startswith("CREATE OR REPLACE FUNCTION hs_demo.`lakeside-customerservice`.issue_store_credit(")
    assert "order_id BIGINT" in s and "amount DOUBLE" in s and "reason STRING" in s
    assert "SC-'" in s
    assert "RETURNS STRING" in s


def test_grants_split_by_persona(monkeypatch):
    calls = []
    monkeypatch.setattr(tools, "cli", lambda *a, **kw: calls.append((a, kw)) or {})
    tools.grant_functions(make_cfg())
    by_fn = {a[3]: kw["json_body"]["changes"] for a, kw in calls}
    assert {c["principal"] for c in by_fn["hs_demo.lakeside-customerservice.search_policies"]} == {"lakeside_care_leads", "lakeside_seasonal_associates"}
    assert {c["principal"] for c in by_fn["hs_demo.lakeside-customerservice.issue_store_credit"]} == {"lakeside_care_leads"}


def test_managed_mcp_url():
    assert tools.functions_mcp_url(make_cfg()) == "https://example.cloud.databricks.com/api/2.0/mcp/functions/hs_demo/lakeside-customerservice"


def test_search_policies_matches_substrings_so_plurals_hit():
    # "expire" must match "expires": rank by query words contained in the text, not exact tokens.
    s = tools.search_policies_sql(make_cfg())
    assert "instr(lower(text), w)" in s
    assert "length(w) > 2" in s
