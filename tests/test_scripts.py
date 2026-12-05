import tomllib

from scripts import render_agent, teardown
from tests.test_config import make_cfg


def test_agent_toml_template_has_no_workspace_values():
    raw = render_agent.AGENT_TEMPLATE.read_text(encoding="utf-8")
    assert "{{CATALOG}}.{{SCHEMA}}." in raw and "{{GENIE_SPACE_ID}}" in raw
    assert "hs_demo" not in raw


def test_render_agent_toml_fills_names(tmp_path):
    cfg = make_cfg(genie_space_id="space123")
    text = render_agent.render_agent_toml(cfg)
    doc = tomllib.loads(text)
    tools = {t["id"]: t["source"] for t in doc["tools"]}
    assert tools["lakeside_orders"]["space_id"] == "space123"
    assert tools["issue_store_credit"]["function"] == "hs_demo.lakeside-customerservice.issue_store_credit"
    assert doc["experimental"]["model_services"]["agent"]["name"] == "hs_demo.lakeside-customerservice.lakeside_support_claude"


def test_write_keeps_existing_app_yaml(tmp_path):
    app = tmp_path / "app.yaml"
    app.write_text("command: [custom]\n", encoding="utf-8")
    render_agent.write(make_cfg(genie_space_id="s"), project=tmp_path)
    assert app.read_text(encoding="utf-8") == "command: [custom]\n"
    assert (tmp_path / "agent.toml").exists()


def test_write_seeds_app_yaml_from_template(tmp_path):
    render_agent.write(make_cfg(genie_space_id="s"), project=tmp_path)
    assert "start-server" in (tmp_path / "app.yaml").read_text(encoding="utf-8")


def test_teardown_protects_existing():
    plan = teardown.plan(make_cfg())
    names = " ".join(item.name for item in plan)
    for protected in ("hitesh-haiku55", "anthropichitesh"):
        assert protected not in names
    assert not any(item.kind == "schema" for item in plan)
    assert any(item.name.endswith("lakeside_support_claude") for item in plan)


def test_teardown_requires_yes(capsys):
    calls = []
    teardown.main([], runner=lambda item, cfg: calls.append(item), cfg=make_cfg())
    assert calls == []
    assert "--yes" in capsys.readouterr().out


def test_setup_steps_follow_build_order():
    from scripts import setup

    names = [n for n, _ in setup.STEPS]
    order = ["data", "identities", "genie", "tools", "skill", "model_service", "render_agent", "deploy_agent",
             "agent_app_grants", "judge", "policies", "budget_prep", "mcp_service", "dashboard"]
    assert names == order


def test_agent_app_grants(monkeypatch):
    from scripts import setup

    calls = []
    monkeypatch.setattr(setup, "cli", lambda *a, **kw: calls.append((a, kw)) or {"service_principal_client_id": "app-sp"})
    setup.agent_app_grants(make_cfg())
    perms = next(kw["json_body"] for a, kw in calls if a[:2] == ("apps", "update-permissions"))
    assert {e["group_name"] for e in perms["access_control_list"]} == {"lakeside_care_leads", "lakeside_seasonal_associates"}
    skill = next(kw["json_body"] for a, kw in calls if a[:3] == ("grants", "update", "skill"))
    assert skill["changes"] == [{"principal": "app-sp", "add": ["READ_VOLUME"]}]
    cat = next(kw["json_body"] for a, kw in calls if a[:3] == ("grants", "update", "catalog"))
    assert cat["changes"][0]["add"] == ["USE_CATALOG"]


def test_preflight_stops_at_first_failure(capsys):
    from scripts import preflight

    seen = []

    def ok(cfg):
        seen.append("ok")

    def bad(cfg):
        raise RuntimeError("nope")

    rc = preflight.main(make_cfg(), checks=[("first", ok), ("second", bad), ("third", ok)])
    out = capsys.readouterr().out
    assert rc == 1 and seen == ["ok"]
    assert "FAIL second: nope" in out


def test_preflight_names_every_capability():
    from scripts import preflight

    names = [n for n, _ in preflight.CHECKS]
    for cap in ("cli", "model_service", "genie", "tools", "skill", "policies", "apps", "agent", "mcp", "budget_block"):
        assert cap in names


def test_reset_steps_in_order():
    from scripts import reset

    assert [n for n, _ in reset.STEPS] == ["restore_limits_and_grants", "clear_memory", "plant_preference",
                                           "exhaust_budget", "warm_up"]


def test_reset_preference_mentions_store_credit_not_in_data():
    from scripts import reset

    assert "Jordan Ellis" in reset.PREFERENCE and "store credit" in reset.PREFERENCE


def test_rows_finds_the_list_in_any_envelope():
    from scripts import reset

    assert reset.rows({"managed_memory_entries": [{"name": "a"}]}) == [{"name": "a"}]
    assert reset.rows([{"name": "b"}]) == [{"name": "b"}]
    assert reset.rows({}) == []


def test_stage_agent_copies_rendered_files_but_not_venv(tmp_path):
    from scripts import setup

    src = tmp_path / "src"
    (src / ".venv").mkdir(parents=True)
    (src / ".venv" / "big").write_text("x")
    (src / "agent").mkdir()
    (src / "agent" / "a.py").write_text("print()")
    (src / "agent.toml").write_text("[agent]\n")
    (src / "app.yaml").write_text("command: [x]\n")
    out = setup.stage_agent(src, tmp_path / "stage")
    assert (out / "agent.toml").exists() and (out / "app.yaml").exists() and (out / "agent" / "a.py").exists()
    assert not (out / ".venv").exists()
    assert ".git" not in [p.name for p in out.parents if (p / ".git").exists()]


def test_warm_up_retries_once_and_keeps_going(monkeypatch, capsys):
    from lakeside import agent_client
    from scripts import reset

    calls = []

    def fake(q, **kw):
        calls.append(q)
        if len(calls) == 1:
            raise agent_client.AgentCallError("HTTP 504")
        return agent_client.Result(status="completed", text="ok")

    monkeypatch.setattr(agent_client, "invoke", fake)
    reset.warm_up(make_cfg())
    assert len(calls) == len(reset.RUNBOOK_QUESTIONS) + 1
    assert "completed" in capsys.readouterr().out
