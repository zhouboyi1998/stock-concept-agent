"""LangGraph 状态机（S2-B）：Plan-and-Execute 单轮 Agent。

流程：
    START → plan（LLM 产出 JSON 工具计划）
          → execute（逐步调用工具，失败不中断）
          → summarize（基于工具结果生成 Markdown 简报，强制标注数据口径）
          → END

设计要点：
- LLM 以可调用对象注入（llm(messages) -> str），离线测试用 fake LLM，无需网络；
- 工具全部走 src.agent.tools.call_tool，未知工具 / 参数错误只记失败轨迹，不抛异常；
- 未配置 AGENT_LLM_API_KEY 时抛 AgentNotConfiguredError，由 HTTP 层转 503。
"""
from __future__ import annotations

import json
import re
import time
from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from src.agent import tools
from src.agent.contracts import ToolTrace
from src.agent.langgraph_impl import prompts
from src.config import (
    AGENT_LLM_API_KEY,
    AGENT_LLM_BASE_URL,
    AGENT_LLM_MODEL,
    AGENT_MAX_STEPS,
    llm_configured,
)
from src.storage import query

# 汇总上下文里单步工具返回的最大字符数（防止超长 JSON 挤压提示词）
_CONTEXT_LIMIT = 3000

LLMCall = Callable[[list[dict]], str]


class AgentNotConfiguredError(RuntimeError):
    """未配置 LLM Key（HTTP 层转 503 降级提示）。"""


class AgentState(TypedDict, total=False):
    """图状态：问题 → 计划 → 逐步轨迹/结果 → 最终回答。"""

    question: str
    plan: list[dict]
    idx: int
    traces: list[dict]   # ToolTrace.model_dump()
    results: list[dict]  # ToolResult（dict），与 traces 一一对应
    answer: str


# ---------------- 计划解析（容错） ----------------


def _strip_fence(text: str) -> str:
    """去掉 markdown 代码块围栏，兼容 LLM 常见输出习惯。"""
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _extract_object(text: str) -> str:
    """截取首个 '{' 到末个 '}'，容忍前后寒暄文字。"""
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if 0 <= start < end else ""


def parse_plan(text: str, max_steps: int) -> list[dict]:
    """把规划器输出解析为 [{tool, args, purpose}]；任何异常都退化为空计划。"""
    raw = _extract_object(_strip_fence(text))
    if not raw:
        return []
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        return []
    steps = obj.get("steps") if isinstance(obj, dict) else None
    if not isinstance(steps, list):
        return []
    plan: list[dict] = []
    for item in steps:
        if not isinstance(item, dict):
            continue
        name = item.get("tool")
        if not isinstance(name, str) or not name.strip():
            continue
        args = item.get("args")
        plan.append(
            {
                "tool": name.strip(),
                "args": args if isinstance(args, dict) else {},
                "purpose": str(item.get("purpose") or ""),
            }
        )
    # 先剔除非法步骤再截断，避免坏条目挤占步数预算
    return plan[: max(0, int(max_steps))]


# ---------------- 轨迹摘要与汇总上下文 ----------------


def _num(value: Any, nd: int = 2) -> str:
    """数值展示：None 显示 —，其余保留 nd 位小数。"""
    if value is None:
        return "—"
    try:
        return f"{float(value):.{nd}f}"
    except (TypeError, ValueError):
        return str(value)


def _ratio(value: Any, nd: int = 2) -> str:
    """比例转百分比展示（回测指标是 0.2375 形式）。"""
    if value is None:
        return "—"
    try:
        return f"{float(value) * 100:.{nd}f}%"
    except (TypeError, ValueError):
        return str(value)


def _brief(result: dict) -> str:
    """单步结果一句话摘要（前端轨迹面板展示用）。"""
    if not result.get("ok"):
        return f"失败：{result.get('error') or '未知错误'}"
    data = result.get("data") or {}
    tool = result.get("tool")
    try:
        if tool == "search_stock":
            names = "、".join(
                f"{it.get('name')}({it.get('code')})" for it in data.get("items", [])[:3]
            )
            return f"命中 {data.get('count', 0)} 只{('：' + names) if names else ''}"
        if tool == "get_quote":
            info = data.get("info", {})
            return (
                f"{info.get('name')}({info.get('code')}) 收盘 {_num(info.get('close'))}，"
                f"区间涨跌 {_num(info.get('range_pct_chg'))}%"
                f"（截至 {info.get('latest_date')}）"
            )
        if tool == "calc_indicators":
            values = data.get("values", {})
            picks = [f"{k}={_num(values.get(k))}" for k in ("ma20", "rsi14") if k in values]
            return f"指标 {len(values)} 项" + (f"，{('，'.join(picks))}" if picks else "")
        if tool == "screen_stocks":
            return (
                f"命中 {data.get('total', 0)} 只"
                f"（全市场 {data.get('universe', 0)} 只，跳过 {data.get('skipped', 0)} 只）"
            )
        if tool == "run_backtest":
            m = data.get("metrics", {})
            return (
                f"总收益 {_ratio(m.get('total_return'))}，年化 {_ratio(m.get('annual_return'))}，"
                f"最大回撤 {_ratio(m.get('max_drawdown'))}，交易 {m.get('trade_count', 0)} 笔"
            )
        if tool == "get_market_overview":
            b = data.get("breadth", {})
            return (
                f"上涨 {b.get('up', 0)} 家 / 下跌 {b.get('down', 0)} 家 / 平盘 {b.get('flat', 0)} 家"
            )
    except Exception:  # noqa: BLE001 - 摘要仅用于展示，绝不因数据形状异常而中断
        pass
    return "调用成功"


def _render_context(question: str, results: list[dict]) -> str:
    """把问题与各步工具结果拼成汇总提示词。"""
    lines = [f"用户问题：{question}", ""]
    if not results:
        lines.append("（本轮未调用任何工具：只能做定性说明，禁止给出具体数字。）")
    for i, r in enumerate(results, 1):
        lines.append(f"[{i}] 工具 {r.get('tool')}，参数 {json.dumps(r.get('args'), ensure_ascii=False)}")
        if r.get("ok"):
            body = json.dumps(r.get("data"), ensure_ascii=False)
            if len(body) > _CONTEXT_LIMIT:
                body = body[:_CONTEXT_LIMIT] + "…（已截断）"
            lines.append(f"返回：{body}")
            if r.get("data_quality"):
                lines.append(f"数据口径：{r['data_quality']}")
        else:
            lines.append(f"失败：{r.get('error')}")
        lines.append("")
    return "\n".join(lines)


# ---------------- 节点与图 ----------------


def _catalog_text() -> str:
    """工具目录文本（名称 / 描述 / 参数），注入规划提示词。"""
    parts = []
    for spec in tools.tool_catalog():
        params = "，".join(f"{k}: {v}" for k, v in spec["params"].items()) or "无参数"
        parts.append(f"- {spec['name']}：{spec['desc']}；参数：{params}")
    return "\n".join(parts)


def _make_graph(llm: LLMCall, max_steps: int):
    """构建并编译状态机（llm 可注入，便于离线测试）。"""

    def plan_node(state: AgentState) -> dict:
        question = state.get("question", "")
        text = llm(
            [
                {
                    "role": "system",
                    "content": prompts.PLANNER_SYSTEM.format(
                        today=query._latest_bar_date(), catalog=_catalog_text()
                    ),
                },
                {"role": "user", "content": question},
            ]
        )
        return {"plan": parse_plan(text, max_steps), "idx": 0, "traces": [], "results": []}

    def execute_node(state: AgentState) -> dict:
        idx = int(state.get("idx", 0))
        plan = state.get("plan", [])
        step = plan[idx]
        started = time.perf_counter()
        result = tools.call_tool(step.get("tool", ""), step.get("args") or {})
        elapsed = int((time.perf_counter() - started) * 1000)
        trace = ToolTrace(
            step=idx + 1,
            tool=str(result.get("tool") or step.get("tool")),
            args=result.get("args") or step.get("args") or {},
            ok=bool(result.get("ok")),
            brief=_brief(result),
            elapsed_ms=elapsed,
        ).model_dump()
        return {
            "idx": idx + 1,
            "traces": list(state.get("traces", [])) + [trace],
            "results": list(state.get("results", [])) + [result],
        }

    def summarize_node(state: AgentState) -> dict:
        results = state.get("results", [])
        dq = next(
            (
                r["data_quality"]
                for r in reversed(results)
                if r.get("ok") and r.get("data_quality")
            ),
            "",
        )
        text = llm(
            [
                {"role": "system", "content": prompts.SUMMARIZER_SYSTEM},
                {"role": "user", "content": _render_context(state.get("question", ""), results)},
            ]
        )
        answer = (text or "").strip()
        # 兜底：LLM 若漏写口径，强制补在末尾（防幻觉第二道防线）
        if dq and dq not in answer:
            answer = f"{answer}\n\n数据口径：{dq}".strip()
        return {"answer": answer}

    def after_plan(state: AgentState) -> str:
        return "execute" if state.get("plan") else "summarize"

    def after_execute(state: AgentState) -> str:
        return "execute" if int(state.get("idx", 0)) < len(state.get("plan", [])) else "summarize"

    graph = StateGraph(AgentState)
    graph.add_node("plan", plan_node)
    graph.add_node("execute", execute_node)
    graph.add_node("summarize", summarize_node)
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", after_plan, {"execute": "execute", "summarize": "summarize"})
    graph.add_conditional_edges(
        "execute", after_execute, {"execute": "execute", "summarize": "summarize"}
    )
    graph.add_edge("summarize", END)
    return graph.compile()


# ---------------- 对外入口 ----------------


def default_llm() -> LLMCall:
    """按 config 构建 OpenAI 兼容 LLM（DeepSeek 等），返回统一的消息调用函数。"""
    from langchain_openai import ChatOpenAI

    client = ChatOpenAI(
        api_key=AGENT_LLM_API_KEY,
        base_url=AGENT_LLM_BASE_URL,
        model=AGENT_LLM_MODEL,
        temperature=0,
        timeout=120,
        max_retries=1,
    )

    def call(messages: list[dict]) -> str:
        content = client.invoke(messages).content
        if isinstance(content, list):  # 兼容多段内容返回
            return "".join(
                part.get("text", "") if isinstance(part, dict) else str(part) for part in content
            )
        return str(content)

    return call


def run_agent(
    question: str,
    llm: LLMCall | None = None,
    max_steps: int | None = None,
) -> dict:
    """执行一轮问答，返回 {answer, tool_trace, data_quality}。

    - llm 不传时使用 config 中的 OpenAI 兼容接口；未配置 Key 抛 AgentNotConfiguredError；
    - 工具失败不中断流程，轨迹里保留 ok=false 与原因。
    """
    question = (question or "").strip()
    if not question:
        raise ValueError("问题不能为空")
    if llm is None:
        if not llm_configured():
            raise AgentNotConfiguredError(
                "未配置 LLM Key：请在 backend/.env 或环境变量中设置 "
                "AGENT_LLM_API_KEY（可选 AGENT_LLM_BASE_URL / AGENT_LLM_MODEL）"
            )
        llm = default_llm()
    steps = max(1, int(max_steps or AGENT_MAX_STEPS))
    state = _make_graph(llm, steps).invoke({"question": question})
    traces = state.get("traces", [])
    results = state.get("results", [])
    dq = next(
        (r["data_quality"] for r in reversed(results) if r.get("ok") and r.get("data_quality")),
        "",
    )
    return {
        "answer": state.get("answer", ""),
        "tool_trace": traces,
        "data_quality": dq,
    }
