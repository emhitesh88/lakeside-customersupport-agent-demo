from quality import judge


def test_eval_set_has_ten_cases_with_expected_facts():
    cases = judge.load_eval_set()
    assert len(cases) == 10
    for c in cases:
        assert c["inputs"]["query"].strip()
        assert c["expectations"]["expected_facts"], c


def test_eval_set_covers_hero_orders():
    text = " ".join(c["inputs"]["query"] for c in judge.load_eval_set())
    assert "10423" in text and "10587" in text


def test_guideline_names_policy_rules_and_citation():
    g = judge.GUIDELINE.lower()
    assert "refund_policy" in g and "cite" in g


def test_judge_name():
    assert judge.JUDGE_NAME == "policy_adherence"


def test_experiment_name_comes_from_agent_toml():
    assert judge.experiment_name().startswith("/Shared/agentbricks_traces/lakeside-support")


def test_pass_rate_from_assessments():
    assert judge.pass_rate(["yes", "no", "yes", "yes"]) == 0.75
    assert judge.pass_rate([]) == 0.0


def test_span_summary_finds_tools_and_model():
    class S:
        def __init__(self, span_type, name, inputs=None):
            self.span_type, self.name, self.inputs = span_type, name, inputs
    spans = [S("TOOL", "lakeside_orders_ask"), S("TOOL", "recall"),
             S("CHAT_MODEL", "AsyncDatabricksCompletions", {"model": "hs.x.lakeside_support_claude"})]
    s = judge.span_summary(spans)
    assert s["tools"] == ["lakeside_orders_ask", "recall"]
    assert s["models"] == ["hs.x.lakeside_support_claude"]


def test_guideline_scopes_remedy_rules_to_remedy_questions():
    g = judge.GUIDELINE
    assert "Store Credit Terms" in g and "Returns & Refunds" in g
    assert "only when the question" in g


def test_guideline_allows_order_lookups_and_extra_context():
    g = judge.GUIDELINE
    assert "Asking for an order number" in g and "is acceptable" in g
    assert "Do not require details" not in g


def test_experiment_name_falls_back_to_template_when_not_rendered(monkeypatch, tmp_path):
    from quality import judge

    monkeypatch.setattr(judge, "AGENT_TOML", tmp_path / "agent.toml")
    assert judge.experiment_name().startswith("/Shared/agentbricks_traces/")
