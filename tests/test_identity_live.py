import pytest

from lakeside.config import load_config
from tests.live_helpers import q

pytestmark = pytest.mark.live


def _hero_contact(profile):
    cfg = load_config()
    return q(f"SELECT email, phone FROM {cfg.fqn('customers')} WHERE full_name = 'Jordan Ellis'", profile)[0]


def test_care_lead_sees_contact():
    row = _hero_contact(load_config().profile)
    assert row["email"].endswith("@example.com")


def test_seasonal_associate_sees_masked_contact():
    row = _hero_contact(load_config().seasonal_profile)
    assert row == {"email": "***masked***", "phone": "***masked***"}
