"""Live: MLflow traces of the deployed agent, and the policy_adherence eval."""
import uuid

import pytest

from lakeside.agent_client import invoke
from lakeside.config import load_config
from quality import judge

pytestmark = pytest.mark.live


def test_trace_has_spans():
    sid = str(uuid.uuid4())
    invoke("Order 10423 arrived damaged. What remedy do we offer?", session_id=sid, actor=f"t-{sid}")
    mlflow = judge._mlflow(load_config())
    exp = mlflow.get_experiment_by_name(judge.experiment_name())
    traces = mlflow.search_traces(locations=[exp.experiment_id], max_results=5,
                                  order_by=["timestamp_ms DESC"], return_type="list")
    trace = next(t for t in traces if "10423" in (t.info.request_preview or ""))
    s = judge.span_summary(trace.data.spans)
    assert any(t.startswith("lakeside_orders") for t in s["tools"])
    assert "recall" in s["tools"]
    assert any("lakeside_support_claude" in m for m in s["models"])


def test_eval_pass_rate():
    out = judge.run_eval(load_config())
    print(out)
    assert out["n"] == 10
    assert out["pass_rate"] >= 0.8
