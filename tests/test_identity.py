from gateway import identity
from tests.test_config import make_cfg


class FakeCli:
    """Records CLI calls and answers from a scripted table keyed by the first args."""

    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def __call__(self, *args, **kw):
        self.calls.append(args)
        for prefix, ans in self.answers.items():
            if args[: len(prefix)] == prefix:
                if isinstance(ans, Exception):
                    raise ans
                return ans(args) if callable(ans) else ans
        return {}


def test_ensure_group_reuses_existing(monkeypatch):
    fake = FakeCli({("workspace-iam-v2", "list-groups-proxy"): {"groups": [{"group_id": "7", "group_name": "lakeside_care_leads"}]}})
    monkeypatch.setattr(identity, "cli", fake)
    assert identity.ensure_group(make_cfg(), "lakeside_care_leads") == "7"
    assert not any(c[1] == "create-group-proxy" for c in fake.calls)


def test_ensure_group_creates_account_group(monkeypatch):
    fake = FakeCli({
        ("workspace-iam-v2", "list-groups-proxy"): {},
        ("workspace-iam-v2", "create-group-proxy"): {"group_id": "9"},
    })
    monkeypatch.setattr(identity, "cli", fake)
    assert identity.ensure_group(make_cfg(), "lakeside_seasonal_associates") == "9"
    create = [c for c in fake.calls if c[1] == "create-group-proxy"][0]
    assert "--group-name" in create and "lakeside_seasonal_associates" in create


def test_ensure_member_skips_when_present(monkeypatch):
    fake = FakeCli({("workspace-iam-v2", "get-direct-group-member-proxy"): {"principal_id": "1"}})
    monkeypatch.setattr(identity, "cli", fake)
    identity.ensure_member(make_cfg(), "7", "1")
    assert not any(c[1] == "create-direct-group-member-proxy" for c in fake.calls)


def test_ensure_member_adds_when_missing(monkeypatch):
    fake = FakeCli({("workspace-iam-v2", "get-direct-group-member-proxy"): identity.CliError("Error: NOT_FOUND")})
    monkeypatch.setattr(identity, "cli", fake)
    identity.ensure_member(make_cfg(), "7", "1")
    add = [c for c in fake.calls if c[1] == "create-direct-group-member-proxy"][0]
    assert add[2:4] == ("groups/7", "1")


def test_mask_sql_targets_contact_columns():
    stmts = identity.mask_sql(make_cfg())
    joined = "\n".join(stmts)
    assert "is_account_group_member('lakeside_care_leads')" in joined
    assert "ALTER COLUMN email SET MASK" in joined
    assert "ALTER COLUMN phone SET MASK" in joined
    assert "hs_demo.`lakeside-customerservice`.customers" in joined


def test_grants_sql_both_groups_read_only_on_data():
    joined = "\n".join(identity.grants_sql(make_cfg()))
    for g in ("lakeside_care_leads", "lakeside_seasonal_associates"):
        assert f"GRANT USE SCHEMA ON SCHEMA hs_demo.`lakeside-customerservice` TO `{g}`" in joined
        assert f"GRANT SELECT ON SCHEMA hs_demo.`lakeside-customerservice` TO `{g}`" in joined
    assert "MODIFY" not in joined


def test_databrickscfg_profile_block():
    block = identity.profile_block("lakeside-seasonal", "https://h", "app-1", "s3cret")
    assert block.startswith("[lakeside-seasonal]")
    assert "client_id = app-1" in block and "client_secret = s3cret" in block and "host = https://h" in block


def test_upsert_profile_replaces_existing(tmp_path):
    f = tmp_path / ".databrickscfg"
    f.write_text("[DEFAULT]\nhost = x\n\n[lakeside-seasonal]\nhost = old\nclient_id = a\nclient_secret = b\n")
    identity.upsert_profile(f, "lakeside-seasonal", "https://h", "app-2", "new")
    text = f.read_text()
    assert text.count("[lakeside-seasonal]") == 1
    assert "client_id = app-2" in text and "old" not in text
    assert "[DEFAULT]" in text


def test_workspace_access_grants_warehouse_to_sp_app_id(monkeypatch):
    fake = FakeCli({("workspace-iam-v2", "create-workspace-assignment-proxy"): identity.CliError("Error: already exists")})
    monkeypatch.setattr(identity, "cli", fake)
    identity.ensure_workspace_access(make_cfg(), {"id": "5", "application_id": "app-5"})
    perm = [c for c in fake.calls if c[:2] == ("permissions", "update")][0]
    assert perm[2:4] == ("warehouses", "wh1")


def test_ensure_member_adds_when_not_direct_member(monkeypatch):
    err = identity.CliError("Error: Principal 1 is not a direct member of group 7.")
    fake = FakeCli({("workspace-iam-v2", "get-direct-group-member-proxy"): err})
    monkeypatch.setattr(identity, "cli", fake)
    identity.ensure_member(make_cfg(), "7", "1")
    assert any(c[1] == "create-direct-group-member-proxy" for c in fake.calls)


SP_ROW = {"display_name": "lakeside-seasonal-associate", "service_principal_id": "44", "application_id": "app-44"}


def test_ensure_sp_finds_existing_account_sp(monkeypatch):
    fake = FakeCli({("workspace-iam-v2", "list-service-principals-proxy"): [SP_ROW]})
    monkeypatch.setattr(identity, "cli", fake)
    assert identity.ensure_sp(make_cfg()) == {"id": "44", "application_id": "app-44"}
    assert not any(c[1] == "create-service-principal-proxy" for c in fake.calls)


def test_ensure_sp_creates_when_missing(monkeypatch):
    fake = FakeCli({
        ("workspace-iam-v2", "list-service-principals-proxy"): [],
        ("workspace-iam-v2", "create-service-principal-proxy"): SP_ROW,
    })
    monkeypatch.setattr(identity, "cli", fake)
    assert identity.ensure_sp(make_cfg())["application_id"] == "app-44"
