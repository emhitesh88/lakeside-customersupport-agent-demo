import pytest
import requests

from lakeside import gw
from lakeside.config import load_config

pytestmark = pytest.mark.live


def test_skill_served_by_skills_mcp():
    cfg = load_config()
    r = requests.post(f"{cfg.host}/ai-gateway/skills/?schema={cfg.catalog}.{cfg.schema}",
                      headers={"Authorization": f"Bearer {gw.token(cfg.profile)}", "Accept": "application/json, text/event-stream"},
                      json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, timeout=60)
    names = [t["name"] for t in r.json()["result"]["tools"]]
    assert f"skill_{cfg.uc_name('refund_policy')}" in names
