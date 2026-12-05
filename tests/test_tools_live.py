import pytest

from lakeside.config import load_config
from lakeside.dbx import CliError
from tests.live_helpers import q

pytestmark = pytest.mark.live


def test_search_policies_finds_returns_policy():
    cfg = load_config()
    docs = {r["doc"] for r in q(f"SELECT * FROM {cfg.fqn('search_policies')}('tent arrived damaged refund')")}
    assert "Returns & Refunds" in docs


def test_care_lead_can_issue_credit():
    cfg = load_config()
    r = q(f"SELECT {cfg.fqn('issue_store_credit')}(10423, 44.9, 'damaged') AS r")[0]["r"]
    assert r.startswith("Store credit SC-10423-4490")


def test_seasonal_credit_denied():
    cfg = load_config()
    with pytest.raises(CliError, match="INSUFFICIENT_PERMISSIONS|PERMISSION_DENIED"):
        q(f"SELECT {cfg.fqn('issue_store_credit')}(10423, 44.9, 'damaged') AS r", cfg.seasonal_profile)
