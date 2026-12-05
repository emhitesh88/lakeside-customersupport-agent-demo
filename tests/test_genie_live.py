import json
import subprocess

import pytest

from lakeside.config import load_config

pytestmark = pytest.mark.live


def ask(question, profile):
    cfg = load_config()
    out = subprocess.run(["databricks", "genie", "start-conversation", cfg.genie_space_id, question, "--timeout", "3m",
                          "--profile", profile, "-o", "json"], capture_output=True, text=True, check=True).stdout
    body = "\n".join(l for l in out.splitlines() if "skills are not" not in l)
    d = json.loads(body)
    return " ".join(a["text"]["content"] for a in d.get("attachments") or [] if a.get("text"))


def test_order_status_damaged():
    assert "DAMAGED" in ask("What is the shipment status of order 10423?", load_config().profile).upper()
