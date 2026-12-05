"""Regression tests for the final whole-branch review findings."""
import dataclasses
import hashlib
import json

from gateway import identity
from gateway import mcp_service as m
from scripts import gateway_beats as g
from scripts import preflight, reset, teardown
from tests.test_config import make_cfg
from tests.test_gateway_beats import _Fake, _Msg, _RL


# Finding 1: the burst beat must not crash when the Seasonal SP is already over its budget.
def test_burst_reports_budget_block_instead_of_crashing():
    out = g.burst(_Fake([_Msg("hi"), _RL(), Exception("Budget exceeded for this user")]), "m", n=3)
    assert out == [200, 429, "budget"]


# Finding 2: setup must create the bridge app when it does not exist (after a teardown).
def test_bridge_app_created_when_missing(monkeypatch):
    calls = []

    def fake(*a, **kw):
        calls.append(a)
        if a[:2] == ("apps", "get"):
            raise m.CliError("Error: App with name lakeside-support-mcp does not exist or is deleted.")
        return {}
    monkeypatch.setattr(m, "cli", fake)
    m.ensure_bridge_app(make_cfg())
    assert any(a[:2] == ("apps", "create") for a in calls)


def test_bridge_app_not_recreated_when_present(monkeypatch):
    calls = []
    monkeypatch.setattr(m, "cli", lambda *a, **kw: calls.append(a) or {"name": m.BRIDGE_APP})
    m.ensure_bridge_app(make_cfg())
    assert not any(a[:2] == ("apps", "create") for a in calls)


# Finding 3: a stored secret for an older SP must be replaced, not reused with the new client id.
def test_sp_profile_regenerates_secret_for_a_new_sp(monkeypatch, tmp_path):
    (tmp_path / "seasonal.json").write_text(json.dumps({"client_id": "old-app", "secret": "old-secret"}))
    monkeypatch.setattr(identity, "SECRETS_DIR", tmp_path)
    written = []
    monkeypatch.setattr(identity, "upsert_profile", lambda *a: written.append(a))
    monkeypatch.setattr(identity, "cli", lambda *a, **kw: {"secret": "new-secret"})
    identity.ensure_sp_profile(make_cfg(), {"id": "44", "application_id": "new-app"})
    assert written[0][3:] == ("new-app", "new-secret")
    assert json.loads((tmp_path / "seasonal.json").read_text())["client_id"] == "new-app"


def test_sp_profile_reuses_secret_for_the_same_sp(monkeypatch, tmp_path):
    (tmp_path / "seasonal.json").write_text(json.dumps({"client_id": "app-44", "secret": "kept"}))
    monkeypatch.setattr(identity, "SECRETS_DIR", tmp_path)
    written = []
    monkeypatch.setattr(identity, "upsert_profile", lambda *a: written.append(a))
    monkeypatch.setattr(identity, "cli", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("no new secret")))
    identity.ensure_sp_profile(make_cfg(), {"id": "44", "application_id": "app-44"})
    assert written[0][3:] == ("app-44", "kept")


def test_existing_connection_updated_when_sp_changed(monkeypatch, tmp_path):
    secret = tmp_path / "s.json"
    secret.write_text('{"client_id": "new-cid", "secret": "sec"}', encoding="utf-8")
    monkeypatch.setattr(m, "SEASONAL_SECRET", secret)
    calls = []

    def fake(*a, **kw):
        calls.append((a, kw))
        if a[:2] == ("connections", "get"):
            return {"options": {"client_id": "old-cid"}}
        return {}
    monkeypatch.setattr(m, "cli", fake)
    m.ensure_connection(make_cfg(), "https://bridge.example.com")
    upd = next((a, kw) for a, kw in calls if a[:2] == ("connections", "update"))
    assert upd[1]["json_body"]["options"]["client_id"] == "new-cid"


def test_teardown_of_the_sp_removes_its_stored_secret(monkeypatch, tmp_path):
    secret = tmp_path / "seasonal.json"
    secret.write_text("{}")
    monkeypatch.setattr(teardown, "SEASONAL_SECRET", secret)
    monkeypatch.setattr(teardown, "_principal_id", lambda *a: "44")
    monkeypatch.setattr(teardown, "cli", lambda *a, **kw: {})
    teardown.run(teardown.Item("service_principal", "lakeside-seasonal-associate"), make_cfg())
    assert not secret.exists()


# Finding 4: reset must clear memory under the actor id the agent actually writes.
def test_memory_actor_id_matches_agentkit_namespace():
    material = json.dumps(["adb-123.4.azuredatabricks.net", "123", "agent-bricks-lakeside-support",
                           "99@123", "actor", "me@example.com"], separators=(",", ":"))
    want = hashlib.sha256(material.encode()).hexdigest()
    assert reset.memory_actor_id("https://adb-123.4.azuredatabricks.net/", "99", "me@example.com") == want


def test_clear_memory_uses_namespaced_actor(monkeypatch):
    seen = []
    monkeypatch.setattr(reset, "_user_id", lambda cfg: "99")
    monkeypatch.setattr(reset, "_agentbricks", lambda *a, **kw: seen.append(a) or {"memory_entries": []})
    cfg = dataclasses.replace(make_cfg(), host="https://adb-123.4.azuredatabricks.net")
    reset.clear_memory(cfg)
    actor = seen[0][seen[0].index("--actor-id") + 1]
    assert actor == reset.memory_actor_id(cfg.host, "99", cfg.user_email)


# Finding 6: preflight covers the Seasonal identity path, the approval gate and the skill tools.
def test_preflight_covers_seasonal_approval_and_skill():
    names = [n for n, _ in preflight.CHECKS]
    for n in ("seasonal", "approval", "skill_tools"):
        assert n in names
    assert names.index("budget_block") == len(names) - 1


def test_seasonal_check_fails_when_email_not_masked(monkeypatch):
    from lakeside import agent_client

    r = agent_client.Result(status="completed", text="The email is jordan@example.com")
    monkeypatch.setattr(agent_client, "invoke", lambda *a, **kw: r)
    try:
        preflight.check_seasonal(make_cfg())
    except RuntimeError as e:
        assert "masked" in str(e)
    else:
        raise AssertionError("unmasked email passed preflight")


def test_approval_check_needs_a_pending_store_credit(monkeypatch):
    from lakeside import agent_client

    r = agent_client.Result(status="completed", text="Done, credit issued.")
    monkeypatch.setattr(agent_client, "invoke", lambda *a, **kw: r)
    try:
        preflight.check_approval(make_cfg())
    except RuntimeError as e:
        assert "approval" in str(e)
    else:
        raise AssertionError("missing approval gate passed preflight")
