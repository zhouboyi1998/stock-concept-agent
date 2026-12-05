"""Chat API 测试（S2-C）：TestClient 覆盖 422 / 503 / 200 / 500。

不触发真实 LLM：用 monkeypatch 替换路由层的 run_agent 与 llm_configured。
"""
from fastapi.testclient import TestClient

from src.agent.langgraph_impl.graph import AgentNotConfiguredError
from src.api.app import app
from src.api.routers import chat as chat_router

client = TestClient(app)


def _trace() -> dict:
    return {
        "step": 1,
        "tool": "get_quote",
        "args": {"code": "600519"},
        "ok": True,
        "brief": "贵州茅台(600519) 收盘 1485.00",
        "elapsed_ms": 12,
    }


def _result() -> dict:
    return {
        "answer": "贵州茅台近一年区间小幅下跌。\n\n数据口径：截至 2026-12-03 收盘 · 不复权日线",
        "tool_trace": [_trace()],
        "data_quality": "截至 2026-12-03 收盘 · 不复权日线",
    }


# ---------------- 参数校验（422） ----------------


def test_chat_rejects_blank_question():
    assert client.post("/api/chat", json={"question": ""}).status_code == 422
    assert client.post("/api/chat", json={"question": "   "}).status_code == 422


def test_chat_rejects_too_long_question():
    assert client.post("/api/chat", json={"question": "茅" * 501}).status_code == 422


def test_chat_question_is_stripped(monkeypatch):
    seen = {}

    def fake_run(question):
        seen["question"] = question
        return _result()

    monkeypatch.setattr(chat_router, "llm_configured", lambda: True)
    monkeypatch.setattr(chat_router, "run_agent", fake_run)
    assert client.post("/api/chat", json={"question": "  茅台近一年走势  "}).status_code == 200
    assert seen["question"] == "茅台近一年走势"


# ---------------- 降级（503） ----------------


def test_chat_503_without_key(monkeypatch):
    monkeypatch.setattr(chat_router, "llm_configured", lambda: False)
    resp = client.post("/api/chat", json={"question": "茅台近一年走势"})
    assert resp.status_code == 503
    assert "AGENT_LLM_API_KEY" in resp.json()["detail"]


def test_chat_503_on_agent_not_configured(monkeypatch):
    def boom(question):
        raise AgentNotConfiguredError("未配置 LLM Key：请设置 AGENT_LLM_API_KEY")

    monkeypatch.setattr(chat_router, "llm_configured", lambda: True)
    monkeypatch.setattr(chat_router, "run_agent", boom)
    resp = client.post("/api/chat", json={"question": "茅台近一年走势"})
    assert resp.status_code == 503
    assert "AGENT_LLM_API_KEY" in resp.json()["detail"]


# ---------------- 正常与异常 ----------------


def test_chat_200_contract(monkeypatch):
    monkeypatch.setattr(chat_router, "llm_configured", lambda: True)
    monkeypatch.setattr(chat_router, "run_agent", lambda question: _result())
    resp = client.post("/api/chat", json={"question": "茅台近一年走势"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["answer"].startswith("贵州茅台近一年区间小幅下跌")
    assert body["tool_trace"][0]["tool"] == "get_quote"
    assert body["tool_trace"][0]["ok"] is True
    assert body["data_quality"].startswith("截至 2026-12-03")
    assert body["elapsed_ms"] >= 0
    assert body["model"]  # 模型名非空，供前端展示


def test_chat_500_on_agent_error(monkeypatch):
    def boom(question):
        raise RuntimeError("LLM 超时")

    monkeypatch.setattr(chat_router, "llm_configured", lambda: True)
    monkeypatch.setattr(chat_router, "run_agent", boom)
    resp = client.post("/api/chat", json={"question": "茅台近一年走势"})
    assert resp.status_code == 500
    assert "LLM 超时" in resp.json()["detail"]


def test_chat_route_registered():
    paths = app.openapi()["paths"]
    assert "/api/chat" in paths
