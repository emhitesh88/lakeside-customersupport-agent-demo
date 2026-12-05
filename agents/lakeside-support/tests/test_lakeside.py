"""Lakeside-specific wiring: prompt, approval gate on store credit, Skills MCP server."""

from types import SimpleNamespace

from agent import lakeside


def test_uc_tool_name_matches_managed_mcp_naming():
    assert lakeside.uc_tool_name("hs_demo.lakesidecustomerservice.issue_store_credit") == (
        "hs_demo__lakesidecustomerservice__issue_store_credit"
    )


def test_declared_tools_read_from_agent_toml():
    fns = lakeside.declared_uc_functions()
    assert fns["issue_store_credit"].endswith(".issue_store_credit")
    assert fns["search_policies"].endswith(".search_policies")


def test_store_credit_requires_approval():
    from agent.agent import REQUIRE_APPROVAL

    expected = lakeside.uc_tool_name(lakeside.declared_uc_functions()["issue_store_credit"])
    assert REQUIRE_APPROVAL == {expected}


def test_sample_tools_removed():
    from agent.tools import all_tools

    assert "send_message" not in {t.name for t in all_tools()}


def test_instructions_cover_the_demo_rules():
    text = lakeside.INSTRUCTIONS
    for phrase in (
        "Lakeside Outfitters",
        "lakeside_orders",
        "refund-policy",
        "cite",
        "memory",
        "issue_store_credit",
        "$150",
        "masked",
    ):
        assert phrase in text, phrase


def test_create_agent_uses_lakeside_identity(monkeypatch):
    import agent.agent as agent_module

    monkeypatch.setattr(agent_module, "memory_tools", lambda actor: [])
    monkeypatch.setattr(agent_module, "genie_tools", lambda **kw: [])
    monkeypatch.setattr(agent_module, "chat_model", lambda m: m)
    a = agent_module.create_agent("actor")
    assert a.name == "lakeside-support"
    assert a.instructions == lakeside.instructions()


def test_instructions_name_the_skill_full_name():
    assert f"{lakeside.skills_schema()}.refund_policy" in lakeside.instructions()
    assert lakeside.instructions().startswith(lakeside.INSTRUCTIONS)


def test_skills_schema_derived_from_declared_functions():
    assert lakeside.skills_schema() == lakeside.declared_uc_functions()["search_policies"].rsplit(".", 1)[0]


def test_skills_mcp_url():
    client = SimpleNamespace(config=SimpleNamespace(host="https://example.cloud.databricks.com/"))
    assert lakeside.skills_mcp_url(client, "cat.sch") == (
        "https://example.cloud.databricks.com/ai-gateway/skills/?schema=cat.sch"
    )


def test_build_mcp_servers_offers_skills(monkeypatch):
    import agent.mcps as mcps

    made = []
    client = SimpleNamespace(config=SimpleNamespace(host="https://h"))
    monkeypatch.setattr(mcps, "WorkspaceClient", lambda: client)
    monkeypatch.setattr(mcps, "McpServer", lambda **kw: made.append(kw) or kw)
    servers = mcps.build_mcp_servers()
    assert len(servers) == 1
    assert made[0]["name"] == "lakeside_skills"
    assert made[0]["url"].startswith("https://h/ai-gateway/skills/?schema=")


def test_skills_mcp_exposes_only_read_tools(monkeypatch):
    import agent.mcps as mcps

    made = []
    client = SimpleNamespace(config=SimpleNamespace(host="https://h"))
    monkeypatch.setattr(mcps, "WorkspaceClient", lambda: client)
    monkeypatch.setattr(mcps, "McpServer", lambda **kw: made.append(kw) or kw)
    mcps.build_mcp_servers()
    allowed = set(made[0]["tool_filter"]["allowed_tool_names"])
    assert allowed == {"list_skills", "load_skill", "get_skill_files"}


def test_every_answer_cites_a_policy_document():
    assert "Every answer that states a policy must name the policy document" in lakeside.INSTRUCTIONS


def _server(name):
    return SimpleNamespace(name=name, _agentbricks_request_user=True)


def test_role_gated_tool_is_skipped_when_user_lacks_permission():
    from agent.agent import _skip_for_role
    from databricks_agentkit.runtime.auth import AuthError

    for code in ("MCP_TOOL_FAILED", "MCP_PERMISSION_DENIED"):
        assert _skip_for_role(_server("issue_store_credit"), AuthError(code, "x", 502, "issue_store_credit"))


def test_other_tools_and_consent_errors_still_fail_loudly():
    from agent.agent import _skip_for_role
    from databricks_agentkit.runtime.auth import AuthError

    assert not _skip_for_role(_server("lakeside_orders"), AuthError("MCP_TOOL_FAILED", "x", 502))
    assert not _skip_for_role(_server("issue_store_credit"), AuthError("MCP_AUTH_REQUIRED", "x", 401))
    assert not _skip_for_role(_server("issue_store_credit"), RuntimeError("boom"))


def test_prompt_handles_missing_credit_tool():
    assert "If you do not have the issue_store_credit tool" in lakeside.INSTRUCTIONS


def test_prompt_looks_up_contact_details_instead_of_refusing():
    assert "When asked for contact details, look them up with lakeside_orders" in lakeside.INSTRUCTIONS


def test_declared_functions_fall_back_to_template(monkeypatch, tmp_path):
    from agent import lakeside

    monkeypatch.setattr(lakeside, "AGENT_TOML", tmp_path / "agent.toml")
    fns = lakeside.declared_uc_functions()
    assert fns["issue_store_credit"].endswith(".issue_store_credit")
