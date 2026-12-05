from gateway import mcp_service as m
from tests.test_config import make_cfg


def test_connection_body_is_oauth_m2m_mcp_http_connection():
    b = m.connection_body(make_cfg(), "https://bridge.example.com", "cid", "sec")
    assert b["name"] == "lakeside_support_agent_conn"
    assert b["connection_type"] == "HTTP"
    o = b["options"]
    assert o["host"] == "https://bridge.example.com" and o["base_path"] == "/mcp"
    assert o["client_id"] == "cid" and o["client_secret"] == "sec"
    assert o["token_endpoint"] == "https://example.cloud.databricks.com/oidc/v1/token"
    assert o["oauth_scope"] == "all-apis"
    assert "is_mcp_connection" not in o  # rejected on schema-level connections


def test_mcp_service_body_exposes_only_the_ask_tool():
    b = m.mcp_service_body(make_cfg())
    assert b["config"]["source_connection"]["name"] == "connections/hs_demo.lakeside-customerservice.lakeside_support_agent_conn"
    assert b["config"]["include_tool_selectors"] == ["ask_lakeside_support"]


def test_gateway_mcp_url():
    assert m.gateway_mcp_url(make_cfg()) == (
        "https://example.cloud.databricks.com/ai-gateway/mcp-services/hs_demo.lakeside-customerservice.lakeside_support_agent")


def test_bridge_source_path_is_under_the_users_workspace_folder():
    cfg = make_cfg()
    assert m.bridge_source_path(cfg) == f"/Workspace/Users/{cfg.user_email}/lakeside-support-mcp"


def test_grant_execute_to_care_leads_only(monkeypatch):
    calls = []
    monkeypatch.setattr(m, "cli", lambda *a, **kw: calls.append((a, kw)) or {})
    m.grant_execute(make_cfg())
    args, kw = calls[0]
    assert args == ("grants", "update", "mcp_service", "hs_demo.lakeside-customerservice.lakeside_support_agent")
    assert kw["json_body"] == {"changes": [{"principal": "lakeside_care_leads", "add": ["EXECUTE"]}]}


def test_connection_is_created_schema_level_with_bare_name(monkeypatch, tmp_path):
    secret = tmp_path / "s.json"
    secret.write_text('{"client_id": "cid", "secret": "sec"}', encoding="utf-8")
    monkeypatch.setattr(m, "SEASONAL_SECRET", secret)
    calls = []

    def fake(*a, **kw):
        calls.append((a, kw))
        if a[:2] == ("connections", "get"):
            raise m.CliError("Error: Connection 'x' does not exist.")
        return {}
    monkeypatch.setattr(m, "cli", fake)
    m.ensure_connection(make_cfg(), "https://bridge.example.com")
    create = next((a, kw) for a, kw in calls if a[:2] == ("connections", "create"))
    assert "--parent" in create[0] and "schemas/hs_demo.lakeside-customerservice" in create[0]
    assert create[1]["json_body"]["name"] == "lakeside_support_agent_conn"
