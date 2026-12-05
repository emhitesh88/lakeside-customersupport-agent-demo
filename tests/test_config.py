import pytest

from lakeside.config import Config, load_config


def make_cfg(**over):
    base = dict(
        host="https://example.cloud.databricks.com",
        profile="DEFAULT",
        catalog="hs_demo",
        schema="lakeside-customerservice",
        warehouse_id="wh1",
        user_email="me@example.com",
        sp_name="lakeside-seasonal-associate",
        care_group="lakeside_care_leads",
        seasonal_group="lakeside_seasonal_associates",
    )
    base.update(over)
    return Config(**base)


def test_fqn_quoting():
    assert make_cfg().fqn("orders") == "hs_demo.`lakeside-customerservice`.orders"


def test_uc_name():
    assert make_cfg().uc_name("x") == "hs_demo.lakeside-customerservice.x"


def test_schema_resource():
    assert make_cfg().schema_resource == "schemas/hs_demo.lakeside-customerservice"


def test_missing_config_raises(tmp_path):
    with pytest.raises(FileNotFoundError, match="config.example.toml"):
        load_config(tmp_path / "nope.toml")


def test_load_config_reads_optional_ids(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text(
        'host="h"\nprofile="P"\ncatalog="c"\nschema="s"\nwarehouse_id="w"\n'
        'user_email="e"\nsp_name="sp"\ncare_group="cg"\nseasonal_group="sg"\n'
        'genie_space_id="g1"\n'
    )
    cfg = load_config(p)
    assert cfg.genie_space_id == "g1"
    assert cfg.sp_app_id is None


def test_save_value_roundtrip(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text(
        'host="h"\nprofile="P"\ncatalog="c"\nschema="s"\nwarehouse_id="w"\n'
        'user_email="e"\nsp_name="sp"\ncare_group="cg"\nseasonal_group="sg"\n'
    )
    from lakeside.config import save_value

    save_value("sp_app_id", "abc", p)
    assert load_config(p).sp_app_id == "abc"
