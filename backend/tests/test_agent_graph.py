"""Agent 图状态机离线测试（S2-B）：无需网络与 API Key。

- 用 FakeLLM 注入"规划 / 汇总"两种固定输出；
- 用 monkeypatch 替换 tools.call_tool，验证循环、失败继续与轨迹记录；
- 至少一条用例走真实工具注册表，验证未知工具只记失败不抛异常。
"""
import json

import pytest

from src.agent.langgraph_impl import graph as agent_graph
from src.agent.langgraph_impl.graph import AgentNotConfiguredError, parse_plan, run_agent

DQ = "截至 2026-12-03 收盘 · 不复权日线 · 本地 parquet（AkShare/BaoStock）"


class FakeLLM:
    """按消息内容区分角色：含"规划器"返回计划，否则返回汇总答案。"""

    def __init__(self, plan, answer="基于工具结果的简报。"):
        self.plan = plan
        self.answer = answer
        self.calls: list[list[dict]] = []

    def __call__(self, messages):
        self.calls.append(messages)
        if "规划器" in messages[0]["content"]:
            return self.plan if isinstance(self.plan, str) else json.dumps(self.plan, ensure_ascii=False)
        return self.answer


def _ok(tool, data, dq=DQ, args=None):
    return {"ok": True, "tool": tool, "args": args or {}, "data": data, "data_quality": dq, "error": None}


def _fail(tool, error, args=None):
    return {"ok": False, "tool": tool, "args": args or {}, "data": None, "data_quality": "", "error": error}


# ---------------- 计划解析容错 ----------------


def test_parse_plan_plain_and_fenced():
    plan = '{"steps": [{"tool": "get_quote", "args": {"code": "600519"}, "purpose": "走势"}]}'
    assert parse_plan(plan, 4)[0]["tool"] == "get_quote"
    fenced = f"```json\n{plan}\n```"
    assert parse_plan(fenced, 4)[0]["args"] == {"code": "600519"}
    noisy = f"好的，计划如下：\n{plan}\n请确认。"
    assert parse_plan(noisy, 4)[0]["purpose"] == "走势"


def test_parse_plan_tolerates_bad_items_and_limits():
    text = json.dumps(
        {
            "steps": [
                "not-a-dict",
                {"tool": "", "args": {}},
                {"tool": "search_stock", "args": "bad"},
                {"tool": "get_quote", "args": {"code": "600519"}},
                {"tool": "get_market_overview"},
            ]
        }
    )
    plan = parse_plan(text, 2)
    assert len(plan) == 2
    assert plan[0] == {"tool": "search_stock", "args": {}, "purpose": ""}
    assert plan[1]["tool"] == "get_quote"


def test_parse_plan_invalid_json_returns_empty():
    assert parse_plan("我无法回答", 4) == []
    assert parse_plan('{"steps": "oops"}', 4) == []
    assert parse_plan('{"steps": [{"no_tool": 1}]}', 4) == []


# ---------------- 图执行 ----------------


def test_run_agent_loop_and_quality_fallback(monkeypatch):
    calls = []

    def fake_call(name, args=None):
        calls.append((name, args))
        if name == "search_stock":
            return _ok(name, {"count": 1, "items": [{"code": "600519", "name": "贵州茅台"}]}, dq="DQ1")
        return _ok(
            name,
            {"info": {"code": "600519", "name": "贵州茅台", "close": 1485.0,
                      "range_pct_chg": -0.2, "latest_date": "2026-12-03"}},
            dq="DQ2",
        )

    monkeypatch.setattr(agent_graph.tools, "call_tool", fake_call)
    llm = FakeLLM(
        {"steps": [
            {"tool": "search_stock", "args": {"keyword": "茅台"}},
            {"tool": "get_quote", "args": {"code": "600519"}, "purpose": "近一年走势"},
        ]},
        answer="茅台近一年区间小幅下跌。",
    )
    out = run_agent("茅台近一年走势如何？", llm=llm)

    assert [c[0] for c in calls] == ["search_stock", "get_quote"]
    assert [t["step"] for t in out["tool_trace"]] == [1, 2]
    assert all(t["ok"] for t in out["tool_trace"])
    assert out["tool_trace"][1]["brief"].startswith("贵州茅台(600519)")
    # 汇总器漏写口径时，用最后一步成功结果兜底追加
    assert out["answer"].endswith("数据口径：DQ2")
    assert out["data_quality"] == "DQ2"
    # 规划提示词包含工具目录与最新交易日
    system_prompt = llm.calls[0][0]["content"]
    assert "search_stock" in system_prompt and "run_backtest" in system_prompt
    assert "今天是 " in system_prompt


def test_run_agent_continues_after_tool_failure(monkeypatch):
    def fake_call(name, args=None):
        if name == "screen_stocks":
            return _fail(name, "条件字段不合法: foo")
        return _ok(name, {"breadth": {"up": 3200, "down": 1800, "flat": 200}}, dq="DQ1", args=args)

    monkeypatch.setattr(agent_graph.tools, "call_tool", fake_call)
    llm = FakeLLM(
        {"steps": [
            {"tool": "screen_stocks", "args": {"conditions": [{"field": "foo"}]}},
            {"tool": "get_market_overview"},
        ]},
        answer="部分数据缺失，涨跌家数见上。",
    )
    out = run_agent("今天市场怎么样", llm=llm)

    assert [t["ok"] for t in out["tool_trace"]] == [False, True]
    assert out["tool_trace"][0]["brief"].startswith("失败：")
    assert out["answer"].endswith("数据口径：DQ1")
    # 汇总上下文里包含失败原因，提示 LLM 不要编造
    summary_user = llm.calls[-1][1]["content"]
    assert "失败：条件字段不合法" in summary_user


def test_run_agent_empty_plan_skips_tools(monkeypatch):
    def fake_call(name, args=None):  # pragma: no cover - 不应被调用
        raise AssertionError("空计划不应调用工具")

    monkeypatch.setattr(agent_graph.tools, "call_tool", fake_call)
    out = run_agent("你好", llm=FakeLLM({"steps": []}, answer="你好，我可以帮你做 A 股量化分析。"))

    assert out["tool_trace"] == []
    assert out["answer"] == "你好，我可以帮你做 A 股量化分析。"
    assert out["data_quality"] == ""


def test_run_agent_unknown_tool_recorded_as_failure():
    # 不 mock：未知工具由真实注册表返回 ok=False，图不应中断
    llm = FakeLLM({"steps": [{"tool": "drop_table", "args": {}}]}, answer="该请求无法执行。")
    out = run_agent("删库", llm=llm)

    assert out["tool_trace"][0]["ok"] is False
    assert "未知工具" in out["tool_trace"][0]["brief"]
    assert "数据口径" not in out["answer"]


def test_run_agent_not_configured(monkeypatch):
    monkeypatch.setattr(agent_graph, "llm_configured", lambda: False)
    with pytest.raises(AgentNotConfiguredError, match="AGENT_LLM_API_KEY"):
        run_agent("茅台近一年走势")


def test_run_agent_requires_question():
    with pytest.raises(ValueError):
        run_agent("   ", llm=FakeLLM({"steps": []}))
