from scripts import ask_as_seasonal as s


def test_boxed_output_has_persona_header_and_wraps():
    out = s.boxed("Seasonal Associate", "word " * 40, width=40)
    lines = out.splitlines()
    assert "Seasonal Associate" in lines[1]
    assert all(len(l) <= 40 for l in lines)
    assert lines[0].startswith("+") and lines[-1].startswith("+")


def test_ask_uses_seasonal_profile(monkeypatch):
    seen = {}

    def fake_invoke(text, **kw):
        seen.update(kw, text=text)
        return type("R", (), {"text": "ok"})()

    monkeypatch.setattr(s, "invoke", fake_invoke)
    assert s.ask_as_seasonal("hi") == "ok"
    assert seen["profile"] == "lakeside-seasonal" and seen["text"] == "hi"
