from gateway import policies
from tests.test_config import make_cfg


def _by_name():
    return {p["name"]: p for p in policies.service_policies()}


def test_pii_mask_policy_matches_ui_created_shape():
    p = _by_name()["lakeside_pii_mask"]
    assert p["handler"] == "system.ai.detect_sensitive_data"
    assert p["policy_type"] == "POLICY_TYPE_BUILTIN"
    assert p["options"] == {"action": "transform", "categories": "class.email_address,class.phone_number",
                            "dry_run": "false", "phases": "pre_call,post_call"}


def test_credit_card_denied_on_input():
    p = _by_name()["lakeside_card_deny"]
    assert p["handler"] == "system.ai.detect_sensitive_data"
    assert p["options"]["categories"] == "class.credit_card"
    assert p["options"]["phases"] == "pre_call"
    assert p["options"]["action"] == policies.DENY_ACTION


def test_jailbreak_blocked_on_input():
    p = _by_name()["lakeside_block_jailbreak"]
    assert p["handler"] == "system.ai.block_jailbreak"
    assert p["options"]["phases"] == "pre_call"


def test_ranks_unique_and_deny_runs_before_mask():
    ps = _by_name()
    ranks = [p["rank"] for p in ps.values()]
    assert len(set(ranks)) == len(ranks)
    assert ps["lakeside_card_deny"]["rank"] < ps["lakeside_pii_mask"]["rank"]


def test_apply_patches_only_service_policies(monkeypatch):
    calls = []
    monkeypatch.setattr(policies, "cli", lambda *a, **kw: calls.append((a, kw)) or {})
    policies.apply(make_cfg())
    args, kw = calls[0]
    assert args[:2] == ("api", "patch")
    assert args[2] == ("/api/2.1/unity-catalog/model-services/hs_demo.lakeside-customerservice.lakeside_support_claude"
                       "?update_mask=config.service_policies")
    assert kw["json_body"] == {"config": {"service_policies": policies.service_policies()}}


def test_jailbreak_has_evaluator_model_service():
    assert _by_name()["lakeside_block_jailbreak"]["options"]["model_service"] == policies.EVALUATOR
    assert policies.EVALUATOR.startswith("system.ai.")


def test_evaluator_is_a_model_service_name_not_a_model_name():
    # Model services are system.ai.claude-*; the databricks-claude-* names are models, not services.
    assert policies.EVALUATOR == "system.ai.claude-haiku-5-5"
