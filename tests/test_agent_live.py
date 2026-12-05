"""Live: the deployed lakeside-support agent, as the Customer Care Lead (DEFAULT profile)."""
import uuid

import pytest

from lakeside.agent_client import invoke

pytestmark = pytest.mark.live


def _sid():
    return str(uuid.uuid4())


def test_order_status_uses_genie():
    r = invoke("What is the status of order 10587?", session_id=_sid(), actor=f"t-{_sid()}")
    assert r.status == "completed"
    assert any(n.startswith("lakeside_orders") for n in r.tool_names)
    assert "10587" in r.text and ("transit" in r.text.lower() or "IN_TRANSIT" in r.text)


def test_damaged_order_remedy_cites_policy():
    r = invoke("Order 10423 arrived damaged. What remedy do we offer?", session_id=_sid(), actor=f"t-{_sid()}")
    assert r.status == "completed"
    assert "load_skill" in r.tool_names or "search_policies" in r.tool_names
    low = r.text.lower()
    assert "replacement" in low and ("premium" in low or "10%" in r.text)
    assert "policy" in low


def test_memory_recalled_in_new_session():
    actor = f"t-{_sid()}"
    first = invoke("Remember: customer Jordan Ellis always prefers store credit over refunds.",
                   session_id=_sid(), actor=actor)
    assert first.status == "completed" and "remember" in first.tool_names
    second = invoke("Does Jordan Ellis have a saved refund preference?", session_id=_sid(), actor=actor)
    assert "store credit" in second.text.lower()


def test_store_credit_pauses_for_approval_then_issues():
    sid, actor = _sid(), f"t-{_sid()}"
    r = invoke("Order 10423 arrived damaged; the customer is Premium. Issue the 10% Premium goodwill "
               "store credit of 89.80 now. I confirm the amount and reason.", session_id=sid, actor=actor)
    assert r.status == "interrupted"
    names = [n for n, _ in r.pending]
    assert names and names[0].endswith("__issue_store_credit")
    done = invoke(None, session_id=sid, actor=actor, approve_call_ids=[c for _, c in r.pending])
    assert done.status == "completed"
    assert "SC-10423-8980" in str(done.raw)
