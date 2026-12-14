"""Golgi's session-scoped Codex runtime handoff."""

from hermes_cli import codex_runtime_switch
from tools import approval
from tools.terminal_tool import _get_approval_callback, set_approval_callback
from tui_gateway import server


def test_codex_runtime_changes_only_the_selected_session(monkeypatch):
    calls = []

    class Agent:
        provider = "openai-codex"
        model = "gpt-codex"
        api_key = "test-key"
        base_url = "https://chatgpt.com/backend-api/codex"
        api_mode = "codex_responses"

        def switch_model(self, **kwargs):
            calls.append(kwargs)
            self.api_mode = kwargs["api_mode"]

    selected = {"agent": Agent(), "running": False}
    sibling = {"agent": Agent(), "running": False}
    monkeypatch.setattr(server, "_sess", lambda params, rid: (selected, None))
    monkeypatch.setattr(codex_runtime_switch, "check_codex_binary_ok", lambda: (True, "test"))
    monkeypatch.setattr(server, "_persist_live_session_runtime", lambda session: None)
    monkeypatch.setattr(server, "_emit_session_info_for_session", lambda sid, session: None)

    result = server._methods["session.runtime.set"](
        "r1", {"session_id": "selected", "runtime": "codex_app_server"}
    )

    assert result["result"]["runtime"] == "codex_app_server"
    assert selected["agent"].api_mode == selected["model_override"]["api_mode"] == "codex_app_server"
    assert sibling["agent"].api_mode == "codex_responses"
    assert len(calls) == 1
    assert server._methods["session.runtime.set"](
        "r2", {"session_id": "selected", "runtime": "codex_app_server"}
    )["result"]["runtime"] == "codex_app_server"
    assert len(calls) == 1


def test_codex_approval_uses_the_gateway_gate_with_one_time_choices(monkeypatch):
    sid = "golgi-codex-approval"
    server._sessions[sid] = {"agent": type("Agent", (), {"api_mode": "codex_app_server"})()}
    seen = []
    monkeypatch.setattr(approval, "_run_approval_gate", lambda **kwargs: seen.append(kwargs) or {"approved": True})
    monkeypatch.setattr(approval, "_match_user_deny_rule", lambda command: None)
    try:
        server._wire_callbacks(sid)
        callback = _get_approval_callback()
        assert callback("rm -rf /", "delete") == "deny"
        assert not seen
        assert callback("git status", "Codex requests exec") == "once"
        assert seen[0]["display_target"] == "git status"
        assert seen[0]["allow_permanent"] is False
        assert seen[0]["allow_session"] is False
    finally:
        set_approval_callback(None)
        server._sessions.pop(sid, None)
