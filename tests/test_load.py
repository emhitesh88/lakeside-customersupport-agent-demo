from data import load
from tests.test_config import make_cfg


class Recorder:
    def __init__(self):
        self.cli_calls, self.sql_calls = [], []

    def cli(self, *args, **kw):
        self.cli_calls.append(args)
        return {}

    def sql(self, statement, **kw):
        self.sql_calls.append(statement)
        return []


def test_load_builds_ctas_for_every_table(monkeypatch, tmp_path):
    rec = Recorder()
    monkeypatch.setattr(load, "cli", rec.cli)
    monkeypatch.setattr(load, "sql", rec.sql)
    load.load(make_cfg(), workdir=tmp_path, frames={"orders": __import__("pandas").DataFrame({"a": [1]})})
    ctas = [s for s in rec.sql_calls if s.startswith("CREATE OR REPLACE TABLE")]
    assert any("hs_demo.`lakeside-customerservice`.orders" in s for s in ctas)
    assert any("hs_demo.`lakeside-customerservice`.policy_chunks" in s for s in ctas)
    assert all("read_files('/Volumes/hs_demo/lakeside-customerservice/raw/" in s for s in ctas)


def test_load_creates_volumes_idempotently(monkeypatch, tmp_path):
    rec = Recorder()
    monkeypatch.setattr(load, "cli", rec.cli)
    monkeypatch.setattr(load, "sql", rec.sql)
    load.load(make_cfg(), workdir=tmp_path, frames={})
    vols = [s for s in rec.sql_calls if s.startswith("CREATE VOLUME IF NOT EXISTS")]
    assert {v.split(".")[-1] for v in vols} == {"raw", "policy_docs"}


def test_load_uploads_pdfs(monkeypatch, tmp_path):
    rec = Recorder()
    monkeypatch.setattr(load, "cli", rec.cli)
    monkeypatch.setattr(load, "sql", rec.sql)
    load.load(make_cfg(), workdir=tmp_path, frames={})
    cps = [a for a in rec.cli_calls if a[:2] == ("fs", "cp")]
    assert any(str(a[3]).startswith("dbfs:/Volumes/hs_demo/lakeside-customerservice/policy_docs/") for a in cps)
    assert sum(str(a[2]).endswith(".pdf") for a in cps) == 5
