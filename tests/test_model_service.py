from gateway import model_service as ms
from tests.test_config import make_cfg


def test_payload_primary_and_fallback():
    p = ms.build_payload(make_cfg())
    r = p["config"]["routing"]
    assert [d["pay_per_token_config"]["model"] for d in r["destinations"]] == ["models/system.ai.databricks-claude-haiku-5-5"]
    assert [d["pay_per_token_config"]["model"] for d in r["fallback"]["destinations"]] == ["models/system.ai.databricks-claude-sonnet-5-5"]
    assert all(d["destination_type"] == "DESTINATION_TYPE_PAY_PER_TOKEN_FOUNDATION_MODEL" for d in r["destinations"] + r["fallback"]["destinations"])


def test_payload_rate_limits():
    limits = ms.build_payload(make_cfg())["config"]["rate_limits"]
    default = [l for l in limits if l["key"] == "RATE_LIMIT_KEY_USER_DEFAULT"][0]
    group = [l for l in limits if l["key"] == "RATE_LIMIT_KEY_USER_GROUP"][0]
    assert default["requests"] == 30 and default["renewal_period"] == "RATE_LIMIT_RENEWAL_PERIOD_MINUTE"
    assert group["principal"] == "lakeside_seasonal_associates" and group["requests"] == 3


def test_payload_inference_table():
    it = ms.build_payload(make_cfg())["config"]["inference_table"]
    assert it == {"parent": "schemas/hs_demo.lakeside-customerservice", "table_name_prefix": "lakeside_support_claude"}


def test_payload_can_override_seasonal_limit():
    limits = ms.build_payload(make_cfg(), seasonal_rpm=0)["config"]["rate_limits"]
    assert [l for l in limits if l["key"] == "RATE_LIMIT_KEY_USER_GROUP"][0]["requests"] == 0


def test_ensure_creates_when_missing(monkeypatch):
    calls = []

    def fake(*args, **kw):
        calls.append(args)
        if args[1] == "get-model-service":
            raise ms.CliError("Error: RESOURCE_DOES_NOT_EXIST")
        return {"name": "x"}

    monkeypatch.setattr(ms, "cli", fake)
    ms.ensure_model_service(make_cfg(), grant=False)
    create = [c for c in calls if c[1] == "create-model-service"][0]
    assert create[2:4] == ("schemas/hs_demo.lakeside-customerservice", "lakeside_support_claude")


def test_ensure_updates_rate_limits_when_exists(monkeypatch):
    calls = []

    def fake(*args, **kw):
        calls.append(args)
        return {"name": "model-services/hs_demo.lakeside-customerservice.lakeside_support_claude"}

    monkeypatch.setattr(ms, "cli", fake)
    ms.ensure_model_service(make_cfg(), grant=False)
    upd = [c for c in calls if c[1] == "update-model-service"][0]
    assert upd[2] == "model-services/hs_demo.lakeside-customerservice.lakeside_support_claude"
    assert upd[3] == "config.rate_limits"  # API: config.routing "not yet supported" on update
    assert not any(c[1] == "create-model-service" for c in calls)


def test_grant_execute_to_both_groups(monkeypatch):
    calls = []
    monkeypatch.setattr(ms, "cli", lambda *a, **kw: calls.append((a, kw)) or {})
    ms.grant_execute(make_cfg(), "model_service", "lakeside_support_claude", ["lakeside_care_leads", "lakeside_seasonal_associates"])
    args, kw = calls[0]
    assert args == ("grants", "update", "model_service", "hs_demo.lakeside-customerservice.lakeside_support_claude")
    assert kw["json_body"] == {"changes": [
        {"principal": "lakeside_care_leads", "add": ["EXECUTE"]},
        {"principal": "lakeside_seasonal_associates", "add": ["EXECUTE"]},
    ]}


def test_gw_client_base_url():
    from lakeside import gw

    assert gw.base_url(make_cfg()) == "https://example.cloud.databricks.com/ai-gateway/mlflow/v1"


def test_gw_token_uses_sdk_auth_header(monkeypatch):
    from lakeside import gw

    class FakeSdkConfig:
        def __init__(self, profile):
            self.profile = profile

        def authenticate(self):
            return {"Authorization": f"Bearer tok-{self.profile}"}

    monkeypatch.setattr(gw, "SdkConfig", FakeSdkConfig)
    assert gw.token("lakeside-seasonal") == "tok-lakeside-seasonal"


def test_service_name_contains_claude():
    # databricks-openai picks its Claude reasoning adapter by model name; without "claude" in the
    # name, streamed reasoning parts crash the Agents SDK (ResponseTextDeltaEvent delta is a list).
    assert "claude" in ms.SERVICE_ID
