import json

from lakeside import agent_client as ac


def test_body_for_messages_carries_session_and_actor():
    body = ac.build_body("hello", session_id="s1", actor="a1", invocation_id="i1")
    assert body == {"id": "i1", "session_id": "s1",
                    "input": {"messages": [{"role": "user", "content": "hello"}], "actor": "a1"}}


def test_body_for_resume_approve():
    body = ac.build_body(None, session_id="s1", actor="a1", invocation_id="i2", approve_call_ids=["c1"])
    assert body["input"]["messages"] == []
    assert body["input"]["resume"] == {"decisions": [{"type": "approve", "call_id": "c1"}]}


def test_command_uses_profile_routing_key_and_app():
    cmd = ac.build_command({"id": "i", "session_id": "s1", "input": {}}, profile="lakeside-seasonal")
    assert cmd[:3] == ["agentbricks", "-p", "lakeside-seasonal"]
    assert cmd[3:6] == ["-o", "json", "endpoint"]
    assert ac.APP in cmd and "/api/invocations" in cmd
    assert cmd[cmd.index("--routing-key") + 1] == "s1"
    assert json.loads(cmd[cmd.index("--json") + 1])["session_id"] == "s1"


def test_env_disables_msys_path_conversion_and_hints():
    env = ac.cli_env({})
    assert env["MSYS_NO_PATHCONV"] == "1" and env["AGENTBRICKS_DISABLE_AGENT_HINT"] == "1"
    assert env["PYTHONIOENCODING"] == "utf-8"


def test_parse_result_extracts_text_tools_and_interrupts():
    raw = {"status": "interrupted", "output": {"status": "interrupted", "output": [
        {"role": "assistant", "content": "", "tool_calls": [{"name": "lakeside_orders", "args": {}}]},
        {"role": "assistant", "content": "Order 10423 was damaged."},
        {"type": "interrupt", "id": "c9", "value": {"action_requests": [{"name": "x__issue_store_credit", "call_id": "c9", "args": {}}]}},
    ]}}
    r = ac.parse_result(raw)
    assert r.status == "interrupted"
    assert r.text == "Order 10423 was damaged."
    assert r.tool_names == ["lakeside_orders"]
    assert r.pending == [("x__issue_store_credit", "c9")]


def test_parse_result_unwraps_cli_json_envelope():
    raw = {"url": "u", "status_code": 200, "body": {"status": "completed",
           "output": {"status": "completed", "output": [{"role": "assistant", "content": "Hi"}]}}}
    r = ac.parse_result(raw)
    assert r.status == "completed" and r.text == "Hi"


def test_parse_result_prefers_agent_output_status():
    raw = {"status": "completed", "output": {"status": "interrupted", "output": [
        {"type": "interrupt", "value": {"action_requests": [{"name": "t", "call_id": "c"}]}}]}}
    assert ac.parse_result(raw).status == "interrupted"
