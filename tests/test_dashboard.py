import json
import re

from dashboards import deploy
from tests.test_config import make_cfg

IDS = {"AGENT_SP": "agent-sp-id", "SEASONAL_SP": "seasonal-sp-id", "BRIDGE_SP": "bridge-sp-id"}


def _dash():
    return json.loads(deploy.TEMPLATE.read_text(encoding="utf-8"))


def _widgets():
    return [item for item in _dash()["pages"][0]["layout"]]


def test_template_has_no_workspace_ids_or_names():
    raw = deploy.TEMPLATE.read_text(encoding="utf-8")
    assert "hs_demo" not in raw and "@" not in raw
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-", raw)


def test_render_fills_every_placeholder():
    out = deploy.render(deploy.TEMPLATE.read_text(encoding="utf-8"), make_cfg(), IDS)
    assert "{{" not in out
    assert "'hs_demo.lakeside-customerservice.lakeside_support_claude'" in out
    assert "'seasonal-sp-id'" in out
    json.loads(out)


def test_render_refuses_unknown_placeholders():
    try:
        deploy.render("{{NOPE}}", make_cfg(), IDS)
    except KeyError as e:
        assert "NOPE" in str(e)
    else:
        raise AssertionError("expected KeyError")


def test_visual_field_names_match_encodings():
    for item in _widgets():
        w = item["widget"]
        if "spec" not in w:
            continue
        names = {f["name"] for f in w["queries"][0]["query"]["fields"]}
        enc = w["spec"]["encodings"]
        used = [c["fieldName"] for c in enc.get("columns", [])]
        used += [v["fieldName"] for v in enc.values() if isinstance(v, dict) and "fieldName" in v]
        assert set(used) <= names, w["name"]


def test_widget_versions():
    want = {"counter": 2, "table": 2, "bar": 3, "line": 3}
    for item in _widgets():
        spec = item["widget"].get("spec")
        if spec:
            assert spec["version"] == want[spec["widgetType"]], item["widget"]["name"]


def test_rows_fill_twelve_columns():
    rows = {}
    for item in _widgets():
        p = item["position"]
        rows.setdefault(p["y"], 0)
        rows[p["y"]] += p["width"]
    assert all(v == 12 for v in rows.values()), rows


def test_query_lines_end_with_whitespace():
    for ds in _dash()["datasets"]:
        assert all(l[-1] in " \n" for l in ds["queryLines"]), ds["name"]


def test_find_existing_dashboard_by_name():
    listing = [{"display_name": "Other", "dashboard_id": "a"},
               {"display_name": deploy.DISPLAY_NAME, "dashboard_id": "b", "lifecycle_state": "ACTIVE"}]
    assert deploy.find_existing(listing) == "b"
    assert deploy.find_existing([{"display_name": deploy.DISPLAY_NAME, "dashboard_id": "c",
                                  "lifecycle_state": "TRASHED"}]) is None
