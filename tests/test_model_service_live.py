import openai
import pytest

from lakeside import gw
from lakeside.config import load_config

pytestmark = pytest.mark.live
MODEL = "hs_demo.lakesidecustomerservice.lakeside_support_claude"


def _ask(profile=None):
    cfg = load_config()
    return gw.client(cfg, profile).responses.create(
        model=cfg.uc_name("lakeside_support_claude"), input=[{"role": "user", "content": "Say hi in two words."}], max_output_tokens=20)


def test_care_lead_gets_answer():
    assert _ask().output_text.strip()


def test_seasonal_burst_hits_429():
    cfg = load_config()
    codes = []
    for _ in range(6):
        try:
            _ask(cfg.seasonal_profile)
            codes.append(200)
        except openai.RateLimitError:
            codes.append(429)
    assert 429 in codes, codes
