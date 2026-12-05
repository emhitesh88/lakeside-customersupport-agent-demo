import json
import subprocess

import pytest

from lakeside import dbx


class FakeRun:
    def __init__(self, rc=0, out="", err=""):
        self.calls = []
        self.rc, self.out, self.err = rc, out, err

    def __call__(self, args, **kw):
        self.calls.append((args, kw))
        return subprocess.CompletedProcess(args, self.rc, self.out, self.err)


def test_cli_adds_profile_and_json_output(monkeypatch):
    fake = FakeRun(out=json.dumps({"userName": "u"}))
    monkeypatch.setattr(dbx.subprocess, "run", fake)
    assert dbx.cli("current-user", "me", profile="P") == {"userName": "u"}
    args = fake.calls[0][0]
    assert args[:3] == ["databricks", "current-user", "me"]
    assert "--profile" in args and args[args.index("--profile") + 1] == "P"
    assert "-o" in args and args[args.index("-o") + 1] == "json"


def test_cli_passes_json_body(monkeypatch):
    fake = FakeRun(out="{}")
    monkeypatch.setattr(dbx.subprocess, "run", fake)
    dbx.cli("x", json_body={"a": 1}, profile="P")
    args = fake.calls[0][0]
    assert json.loads(args[args.index("--json") + 1]) == {"a": 1}


def test_cli_raises_on_error(monkeypatch):
    monkeypatch.setattr(dbx.subprocess, "run", FakeRun(rc=1, err="Error: RESOURCE_DOES_NOT_EXIST: nope"))
    with pytest.raises(dbx.CliError) as e:
        dbx.cli("x", profile="P")
    assert e.value.not_found


def test_cli_non_json_output_returned_as_text(monkeypatch):
    monkeypatch.setattr(dbx.subprocess, "run", FakeRun(out="plain text"))
    assert dbx.cli("x", profile="P") == "plain text"


def test_cli_strips_skills_banner(monkeypatch):
    out = "\nDatabricks skills are not installed. To work with Databricks reliably, first run: databricks aitools install\n[1, 2]"
    monkeypatch.setattr(dbx.subprocess, "run", FakeRun(out=out))
    assert dbx.cli("x", profile="P") == [1, 2]


def test_exists_false_on_not_found():
    def boom():
        raise dbx.CliError("Error: NOT_FOUND")

    assert dbx.exists(boom) is False


def test_exists_reraises_other_errors():
    def boom():
        raise dbx.CliError("Error: PERMISSION_DENIED")

    with pytest.raises(dbx.CliError):
        dbx.exists(boom)


def test_sql_uses_aitools_query(monkeypatch):
    fake = FakeRun(out=json.dumps([{"n": 1}]))
    monkeypatch.setattr(dbx.subprocess, "run", fake)
    rows = dbx.sql("SELECT 1 AS n", profile="P", warehouse_id="w")
    assert rows == [{"n": 1}]
    args = fake.calls[0][0]
    assert args[1:5] == ["experimental", "aitools", "tools", "query"]
    assert "SELECT 1 AS n" in args


def test_not_found_recognises_resource_not_found_wording():
    assert dbx.CliError("Error: Resource not found").not_found
