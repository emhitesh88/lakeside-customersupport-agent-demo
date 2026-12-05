import openai
import pytest

from gateway import budget
from tests.test_config import make_cfg


def test_tag_command_targets_model_service(monkeypatch):
    calls = []
    monkeypatch.setattr(budget, "cli", lambda *a, **kw: calls.append(a) or {})
    budget.tag_model_service(make_cfg())
    assert calls[0] == ("entity-tag-assignments", "create",
                        "hs_demo.lakeside-customerservice.lakeside_support_claude", "project", "model-services",
                        "--tag-value", "lakeside")


def test_tag_is_idempotent(monkeypatch):
    def boom(*a, **kw):
        raise budget.CliError("Error: tag assignment already exists")
    monkeypatch.setattr(budget, "cli", boom)
    budget.tag_model_service(make_cfg())  # no raise


def test_spec_blocks_by_default_and_overrides_upward():
    spec = budget.budget_spec(make_cfg())
    assert spec["resource_type"] == "Unity Gateway"
    assert spec["resource_tags"] == {"project": "lakeside"}
    assert spec["per_user_default"]["daily_usd"] == budget.SEASONAL_DAILY_USD
    assert spec["per_user_default"]["actions"] == ["Block usage"]
    overrides = {o["group"]: o["daily_usd"] for o in spec["overrides"]}
    assert set(overrides) == {"lakeside_care_leads", budget.RUNTIME_GROUP}
    assert all(v > budget.SEASONAL_DAILY_USD for v in overrides.values())


def test_is_budget_block_detects_budget_errors_not_rate_limits():
    assert budget.is_budget_block(Exception("Your budget is exhausted for this period"))
    assert budget.is_budget_block(Exception("BUDGET_EXCEEDED"))
    assert not budget.is_budget_block(Exception("429 rate limit"))


class _Resp:
    def __init__(self, status):
        self.status_code = status
        self.headers = {}
        self.request = None


class _FakeRateLimit(openai.RateLimitError):
    def __init__(self):
        Exception.__init__(self, "429 slow down")


def _rate_limited():
    return _FakeRateLimit()


def test_exhaust_stops_when_blocked_and_waits_on_429():
    events = iter(["ok", "429", "ok", "blocked"])
    sleeps = []

    def call():
        e = next(events)
        if e == "429":
            raise _rated()
        if e == "blocked":
            raise Exception("budget exhausted")

    _rated = _rate_limited
    out = budget.exhaust(call, max_calls=10, sleep=sleeps.append, clock=iter(range(0, 1000, 1)).__next__)
    assert out == {"blocked": True, "calls": 4}
    assert sleeps == [budget.RATE_LIMIT_WAIT_S]


def test_exhaust_gives_up_after_max_calls():
    out = budget.exhaust(lambda: None, max_calls=3, sleep=lambda s: None, clock=iter(range(1000)).__next__)
    assert out == {"blocked": False, "calls": 3}
