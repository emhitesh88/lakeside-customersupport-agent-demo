import yaml

from scripts import omnigent_run as o
from tests.test_config import make_cfg


def _rendered(**kw):
    return yaml.safe_load(o.render(make_cfg(genie_space_id="space1"), **kw))


def test_template_is_workspace_free():
    raw = o.TEMPLATE.read_text(encoding="utf-8")
    assert "{{HOST}}" in raw and "example" not in raw and "hs_demo" not in raw


def test_render_wires_model_tools_and_profile():
    d = _rendered()
    assert d["executor"]["harness"] == "claude-sdk"
    assert d["executor"]["model"] == "hs_demo.lakeside-customerservice.lakeside_support_claude"
    tools = d["tools"]
    assert tools["lakeside_orders"]["url"] == "https://example.cloud.databricks.com/api/2.0/mcp/genie/space1"
    assert tools["lakeside_functions"]["url"].endswith("/api/2.0/mcp/functions/hs_demo/lakeside-customerservice")
    assert tools["lakeside_skills"]["tools"] == ["list_skills", "load_skill", "get_skill_files"]
    assert {t["databricks_profile"] for t in tools.values()} == {"DEFAULT"}


def test_harness_swap_changes_one_line():
    a = o.render(make_cfg(genie_space_id="s")).splitlines()
    b = o.render(make_cfg(genie_space_id="s"), harness="codex").splitlines()
    assert [(x, y) for x, y in zip(a, b) if x != y] == [("  harness: claude-sdk", "  harness: codex")]


def test_cel_policy_denies_big_credit_only():
    d = _rendered()
    pol = d["policies"]["no_big_credit"]
    assert pol["handler"] == "omnigent.policies.builtins.cel.cel_policy"
    expr = pol["factory_params"]["expression"]
    assert "issue_store_credit" in expr and "200" in expr and '"DENY"' in expr
