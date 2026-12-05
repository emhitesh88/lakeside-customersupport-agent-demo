from mcp_bridge import bridge


def test_invocation_body_carries_question_and_actor():
    body = bridge.invocation_body("Which orders are late?", session_id="s1", invocation_id="i1")
    assert body == {"id": "i1", "session_id": "s1",
                    "input": {"messages": [{"role": "user", "content": "Which orders are late?"}],
                              "actor": bridge.ACTOR}}


def test_answer_text_takes_last_assistant_message():
    resp = {"status": "completed", "output": {"status": "completed", "output": [
        {"role": "assistant", "content": "", "tool_calls": [{"name": "x"}]},
        {"role": "tool", "content": "raw"},
        {"role": "assistant", "content": "Order 10587 is late."}]}}
    assert bridge.answer_text(resp) == "Order 10587 is late."


def test_answer_text_reports_pending_approval():
    resp = {"status": "completed", "output": {"status": "interrupted", "output": [
        {"type": "interrupt", "value": {"action_requests": [{"name": "t", "call_id": "c"}]}}]}}
    assert "approval" in bridge.answer_text(resp).lower()


def test_ask_posts_to_agent_with_bearer_and_routing_key(monkeypatch):
    seen = {}

    class R:
        status_code = 200
        def raise_for_status(self): pass
        def json(self):
            return {"output": {"status": "completed", "output": [{"role": "assistant", "content": "hi"}]}}

    def post(url, json, headers, timeout):
        seen.update(url=url, body=json, headers=headers)
        return R()

    monkeypatch.setattr(bridge, "_agent", lambda: ("https://agent.example", "tok"))
    monkeypatch.setattr(bridge.requests, "post", post)
    assert bridge.ask_lakeside_support("hello") == "hi"
    assert seen["url"] == "https://agent.example/api/invocations"
    assert seen["headers"]["Authorization"] == "Bearer tok"
    assert seen["headers"]["X-Routing-Key"] == seen["body"]["session_id"]


def test_mcp_server_exposes_exactly_one_tool():
    import asyncio
    tools = asyncio.run(bridge.mcp.list_tools())
    assert [t.name for t in tools] == ["ask_lakeside_support"]
