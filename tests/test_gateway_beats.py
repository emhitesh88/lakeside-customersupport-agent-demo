import openai

from scripts import gateway_beats as g


class _Msg:
    def __init__(self, content, extra=None):
        self.choices = [type("C", (), {"message": type("M", (), {"content": content})()})()]
        self.model_extra = extra or {}


class _Fake:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.chat = self
        self.completions = self

    def create(self, **kw):
        o = self.outcomes.pop(0)
        if isinstance(o, Exception):
            raise o
        return o


class _RL(openai.RateLimitError):
    def __init__(self):
        Exception.__init__(self, "429 slow down")


def test_beats_cover_the_gateway_act():
    assert set(g.BEATS) == {"pii", "card", "jailbreak", "burst", "budget"}


def test_burst_reports_statuses():
    out = g.burst(_Fake([_Msg("hi"), _Msg("hi"), _RL()]), "m", n=3)
    assert out == [200, 200, 429]


def test_chat_line_shows_policy_note():
    line = g.describe(_Msg("blocked", {"databricks_service_policy": "lakeside_card_deny"}))
    assert "lakeside_card_deny" in line and "blocked" in line


def test_budget_beat_reports_block():
    out = g.budget_check(_Fake([Exception("Budget exhausted for this period")]), "m")
    assert out.startswith("BLOCKED")
