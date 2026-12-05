import json

from gateway import genie
from tests.test_config import make_cfg


def test_space_covers_all_tables_sorted():
    s = genie.build_serialized_space(make_cfg())
    ids = [t["identifier"] for t in s["data_sources"]["tables"]]
    assert ids == sorted(ids)
    assert {i.split(".")[-1] for i in ids} == {"customers", "orders", "order_items", "products", "shipments", "returns", "store_credits"}
    assert all(i.startswith("hs_demo.lakeside-customerservice.") for i in ids)


def test_space_instructions_explain_domain():
    s = genie.build_serialized_space(make_cfg())
    text = "".join(s["instructions"]["text_instructions"][0]["content"])
    for needle in ("STANDARD", "PREMIUM", "DELIVERED_DAMAGED", "IN_TRANSIT", "promised_delivery"):
        assert needle in text
    assert "VIP" not in text


def test_space_version_and_id_format():
    s = genie.build_serialized_space(make_cfg())
    assert s["version"] == 2
    assert len(s["instructions"]["text_instructions"][0]["id"]) == 32


def test_ensure_reuses_space_by_title(monkeypatch):
    calls = []

    def fake(*args, **kw):
        calls.append(args)
        if args[:2] == ("genie", "list-spaces"):
            return {"spaces": [{"space_id": "abc", "title": "Lakeside Orders"}]}
        return {}

    monkeypatch.setattr(genie, "cli", fake)
    monkeypatch.setattr(genie, "save_value", lambda *a, **k: None)
    assert genie.ensure_genie_space(make_cfg()) == "abc"
    assert not any(c[:2] == ("genie", "create-space") for c in calls)


def test_ensure_creates_and_saves_id(monkeypatch):
    calls, saved = [], {}

    def fake(*args, **kw):
        calls.append(args)
        if args[:2] == ("genie", "list-spaces"):
            return {"spaces": []}
        if args[:2] == ("genie", "create-space"):
            return {"space_id": "new1"}
        return {}

    monkeypatch.setattr(genie, "cli", fake)
    monkeypatch.setattr(genie, "save_value", lambda k, v, *a: saved.update({k: v}))
    assert genie.ensure_genie_space(make_cfg()) == "new1"
    create = [c for c in calls if c[:2] == ("genie", "create-space")][0]
    assert create[2] == "wh1"
    assert json.loads(create[3])["version"] == 2
    assert saved == {"genie_space_id": "new1"}


def test_grant_run_to_both_groups(monkeypatch):
    calls = []
    monkeypatch.setattr(genie, "cli", lambda *a, **kw: calls.append((a, kw)) or {})
    genie.grant_run(make_cfg(), "sp1")
    args, kw = calls[0]
    assert args[:4] == ("permissions", "update", "genie", "sp1")
    assert {a["group_name"] for a in kw["json_body"]["access_control_list"]} == {"lakeside_care_leads", "lakeside_seasonal_associates"}
    assert {a["permission_level"] for a in kw["json_body"]["access_control_list"]} == {"CAN_RUN"}
