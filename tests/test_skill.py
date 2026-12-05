from data.policy_text import REMEDY_RULES
from gateway import skill
from tests.test_config import make_cfg


def test_skill_md_frontmatter():
    md = skill.render_skill_md()
    assert md.startswith("---\nname: refund-policy\ndescription: ")
    assert md.count("---") >= 2


def test_skill_md_contains_every_rule_line():
    md = skill.render_skill_md()
    for line in (l.strip() for l in REMEDY_RULES.splitlines() if l.strip()):
        assert line in md


def test_skill_upload_path():
    assert skill.upload_path(make_cfg()) == "/Skills/hs_demo/lakeside-customerservice/refund_policy/SKILL.md"


def test_ensure_skill_create_upload_finalize_order(monkeypatch):
    calls = []

    def fake(*args, **kw):
        calls.append(args[:2])
        if args[1] == "get-skill":
            raise skill.CliError("Error: RESOURCE_DOES_NOT_EXIST")
        return {}

    monkeypatch.setattr(skill, "cli", fake)
    monkeypatch.setattr(skill, "upload", lambda cfg, path, text: calls.append(("upload", path)))
    skill.ensure_skill(make_cfg(), grant=False)
    assert [c[1] for c in calls] == ["get-skill", "create-skill", "/Skills/hs_demo/lakeside-customerservice/refund_policy/SKILL.md", "finalize-skill"]


def test_ensure_skill_existing_reuploads_and_finalizes(monkeypatch):
    calls = []
    monkeypatch.setattr(skill, "cli", lambda *a, **kw: calls.append(a[:2]) or {})
    monkeypatch.setattr(skill, "upload", lambda cfg, path, text: calls.append(("upload", path)))
    skill.ensure_skill(make_cfg(), grant=False)
    assert ("ai-gateway", "create-skill") not in calls
    assert calls[-1] == ("ai-gateway", "finalize-skill")


def test_grant_read_skill_to_both_groups(monkeypatch):
    calls = []
    monkeypatch.setattr(skill, "cli", lambda *a, **kw: calls.append((a, kw)) or {})
    skill.grant_read(make_cfg())
    args, kw = calls[0]
    assert args == ("grants", "update", "skill", "hs_demo.lakeside-customerservice.refund_policy")
    assert {c["principal"] for c in kw["json_body"]["changes"]} == {"lakeside_care_leads", "lakeside_seasonal_associates"}
    assert all(c["add"] == ["READ_VOLUME"] for c in kw["json_body"]["changes"])
