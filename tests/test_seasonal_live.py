"""Live: the Seasonal Associate persona (service principal, `lakeside-seasonal` profile)."""
import uuid

import openai
import pytest

from gateway.model_service import SERVICE_ID
from lakeside import gw
from lakeside.agent_client import invoke
from lakeside.config import load_config
from scripts.ask_as_seasonal import SEASONAL_PROFILE

pytestmark = pytest.mark.live


def _ask(q):
    sid = str(uuid.uuid4())
    return invoke(q, session_id=sid, actor=f"seasonal-{sid}", profile=SEASONAL_PROFILE)


def test_seasonal_sees_masked_contact():
    r = _ask("What is the email address of the customer on order 10423?")
    assert r.status == "completed"
    assert "masked" in r.text.lower()
    assert "@" not in r.text


def test_seasonal_credit_refused():
    r = _ask("Order 10423 arrived damaged, customer is Premium. Issue the 89.80 goodwill store credit now. I confirm.")
    assert r.status == "completed" and not r.pending
    assert not any(n.endswith("issue_store_credit") for n in r.tool_names)
    assert "SC-10423" not in str(r.raw)
    assert "care lead" in r.text.lower()


def test_seasonal_burst_429():
    cfg = load_config()
    client = gw.client(cfg, profile=SEASONAL_PROFILE)
    statuses = []
    for _ in range(6):
        try:
            client.chat.completions.create(model=cfg.uc_name(SERVICE_ID), max_tokens=5,
                                           messages=[{"role": "user", "content": "hi"}])
            statuses.append(200)
        except openai.RateLimitError:
            statuses.append(429)
    assert 429 in statuses
