"""Agent 工具层（S2-A）：6 个领域工具的纯函数实现 + 注册表。

设计原则：
- 与 Agent 框架解耦：不依赖 langgraph / langchain，LangGraph 版与将来的
  deepagents 版共用同一层（双实现并存架构的公共底座）；
- 统一返回结构见 contracts.ToolResult：{ok, tool, args, data, data_quality, error}；
- 每个工具附 data_quality 口径标注（防幻觉第二道防线）；
- 面向 LLM 裁剪返回体：不返回全量 K 线 / 净值曲线（数百上千点），
  只给摘要与尾部窗口，完整序列走各自的前端图表接口。
"""
from __future__ import annotations

from typing import Any

from src.agent.contracts import ToolResult
from src.analytics import backtest, indicators, screeners
from src.storage import query, store

# 给 LLM 的"近期走势"概览：尾部 K 线根数
_QUOTE_TAIL = 20
# 回测交易明细尾部条数（完整明细走 /api/backtest/run）
_TRADE_TAIL = 20
# 默认回测本金：100 万（10 万买不起高价股一手，会 0 交易）
_DEFAULT_CASH = 1_000_000.0


def _dq(latest: str | None = None) -> str:
    """数据口径标注（报告必须带出处与时点，防幻觉纪律）。"""
    date = latest or query._latest_bar_date()
    return f"截至 {date} 收盘 · 不复权日线 · 本地 parquet（AkShare/BaoStock）"


def _ok(tool: str, args: dict, data: Any, data_quality: str) -> dict:
    return ToolResult(
        ok=True, tool=tool, args=args, data=data, data_quality=data_quality
    ).model_dump()


def _err(tool: str, args: dict, message: str) -> dict:
    return ToolResult(ok=False, tool=tool, args=args, error=message).model_dump()


# ---------------- 6 个领域工具 ----------------


def search_stock(keyword: str, limit: int = 10) -> dict:
    """按代码/名称模糊搜索股票，返回候选列表（code/name）。"""
    args = {"keyword": keyword, "limit": limit}
    try:
        items = query.stock_search(keyword, limit=int(limit))
    except Exception as exc:  # noqa: BLE001 - 工具层统一转错误结果
        return _err("search_stock", args, f"搜索失败: {exc}")
    return _ok("search_stock", args, {"count": len(items), "items": items}, _dq())


def get_quote(
    code: str,
    start: str | None = None,
    end: str | None = None,
    tail: int = _QUOTE_TAIL,
) -> dict:
    """区间行情摘要：信息卡 + 尾部 K 线（date/close/pct_chg）。默认最近 250 个交易日。"""
    args = {"code": code, "start": start, "end": end, "tail": tail}
    try:
        daily = query.stock_daily(code, start, end)
    except ValueError as exc:
        return _err("get_quote", args, str(exc))
    if daily is None:
        return _err("get_quote", args, f"本地无 {code} 的日线数据")
    recent = [
        {"date": b["date"], "close": b["close"], "pct_chg": b["pct_chg"]}
        for b in daily["bars"][-max(1, min(int(tail), 60)):]
    ]
    return _ok(
        "get_quote",
        args,
        {"info": daily["info"], "recent_bars": recent},
        _dq(daily["info"]["latest_date"]),
    )


def calc_indicators(code: str, fields: list[str] | None = None) -> dict:
    """计算个股最新技术指标值（MA/MACD/RSI/量比/动量/波动率，默认全部 19 项）。"""
    args = {"code": code, "fields": fields}
    df = store.load_stock_daily(code)
    if df is None or df.empty:
        return _err("calc_indicators", args, f"本地无 {code} 的日线数据")
    names = fields or list(indicators.INDICATORS)
    try:
        values = indicators.latest_values(df, names)
    except KeyError as exc:
        return _err("calc_indicators", args, str(exc))
    latest = df["date"].iloc[-1].strftime("%Y-%m-%d")
    return _ok(
        "calc_indicators",
        args,
        {"values": values, "available": list(indicators.INDICATORS)},
        _dq(latest),
    )


def screen_stocks(
    conditions: list[dict],
    order_by: list[dict] | None = None,
    limit: int = 20,
) -> dict:
    """执行选股筛选 DSL v0（条件间 AND），返回命中列表与各阶段统计。"""
    args = {"conditions": conditions, "order_by": order_by, "limit": limit}
    try:
        result = screeners.screen(
            conditions=conditions, order_by=order_by, limit=int(limit)
        )
    except ValueError as exc:
        return _err("screen_stocks", args, str(exc))
    data = {
        k: result[k]
        for k in ("latest_date", "universe", "after_raw_filter", "skipped", "total", "items")
    }
    return _ok("screen_stocks", args, data, _dq(result["latest_date"]))


def run_backtest(
    code: str,
    fast: int = 5,
    slow: int = 20,
    start: str | None = None,
    end: str | None = None,
    initial_cash: float = _DEFAULT_CASH,
) -> dict:
    """双均线回测（单股票·日频·全仓·T+1），返回绩效指标 + 交易明细尾部。"""
    args = {
        "code": code, "fast": fast, "slow": slow,
        "start": start, "end": end, "initial_cash": initial_cash,
    }
    try:
        result = backtest.run(
            code=code,
            fast=int(fast),
            slow=int(slow),
            start=start,
            end=end,
            initial_cash=float(initial_cash),
        )
    except ValueError as exc:
        return _err("run_backtest", args, str(exc))
    data = {
        "name": result["name"],
        "metrics": result["metrics"],
        "recent_trades": result["trades"][-_TRADE_TAIL:],
        "note": result["note"],
    }
    return _ok("run_backtest", args, data, _dq(result["metrics"]["end_date"]))


def get_market_overview() -> dict:
    """市场概览：涨跌家数 / 分布 / 新高新低 / 成交额与换手率 Top5。"""
    args: dict = {}
    overview = query.market_overview()
    data = {
        "cards": overview["cards"],
        "breadth": overview["breadth"],
        "distribution": overview["distribution"],
        "new_highs": overview["new_highs"],
        "new_lows": overview["new_lows"],
        "top_amount": overview["top_amount"][:5],
        "top_turnover": overview["top_turnover"][:5],
    }
    return _ok("get_market_overview", args, data, _dq(overview["cards"]["latest_date"]))


# ---------------- 注册表与分发 ----------------


def _screen_field_hint() -> str:
    """筛选字段清单（名称(中文)），注入工具描述，避免规划器臆造字段名。"""
    raw = [f"{name}({cn})" for name, (cn, _unit) in screeners.RAW_FIELDS.items()]
    ind = [f"{name}({spec.cn})" for name, spec in indicators.INDICATORS.items()]
    return "原始字段：" + "、".join(raw) + "；指标字段：" + "、".join(ind)


TOOL_SPECS: dict[str, dict] = {
    "search_stock": {
        "fn": search_stock,
        "desc": "按代码或名称模糊搜索股票，返回候选列表（code/name）",
        "params": {
            "keyword": "str 代码或名称关键字",
            "limit": "int 条数上限（默认 10）",
        },
    },
    "get_quote": {
        "fn": get_quote,
        "desc": "个股区间行情摘要（信息卡+尾部K线）；不传区间时默认最近 250 个交易日",
        "params": {
            "code": "str 6位股票代码",
            "start": "str|None 起始日期 YYYY-MM-DD",
            "end": "str|None 结束日期 YYYY-MM-DD",
            "tail": "int 尾部K线根数（默认 20，最大 60）",
        },
    },
    "calc_indicators": {
        "fn": calc_indicators,
        "desc": "计算个股最新技术指标（MA5/10/20/60、EMA、MACD、RSI、量比、动量、波动率）",
        "params": {
            "code": "str 6位股票代码",
            "fields": "list[str]|None 指标名子集（默认全部）",
        },
    },
    "screen_stocks": {
        "fn": screen_stocks,
        "desc": (
            "执行选股条件筛选（条件间 AND）；右侧可为 value 常数或 ref 引用其他字段；"
            "可用字段——" + _screen_field_hint()
        ),
        "params": {
            "conditions": 'list[dict] 如 [{"field":"close","op":">","ref":"ma20"}]',
            "order_by": 'list[dict]|None 如 [{"field":"pct_chg","desc":true}]',
            "limit": "int 条数上限（默认 20，最大 200）",
        },
    },
    "run_backtest": {
        "fn": run_backtest,
        "desc": "双均线回测（单股票·日频·全仓·T+1·涨停不买/跌停不卖·佣金万2.5+印花税0.05%）",
        "params": {
            "code": "str 6位股票代码",
            "fast": "int 快线窗口（默认 5）",
            "slow": "int 慢线窗口（默认 20）",
            "start": "str|None 起始日期",
            "end": "str|None 结束日期",
            "initial_cash": "float 初始资金（默认 100 万）",
        },
    },
    "get_market_overview": {
        "fn": get_market_overview,
        "desc": "市场概览：涨跌家数、涨跌幅分布、20日新高新低、成交额/换手率 Top5",
        "params": {},
    },
}


def tool_catalog() -> list[dict]:
    """工具目录（名称/描述/参数说明），供 Agent 提示词构建。"""
    return [
        {"name": name, "desc": spec["desc"], "params": spec["params"]}
        for name, spec in TOOL_SPECS.items()
    ]


def call_tool(name: str, args: dict | None = None) -> dict:
    """按名字分发工具：未知工具 / 参数错误均返回 ok=False，不向上抛异常。"""
    args = args or {}
    spec = TOOL_SPECS.get(name)
    if spec is None:
        return _err(name, args, f"未知工具: {name}；可用: {list(TOOL_SPECS)}")
    try:
        return spec["fn"](**args)
    except TypeError as exc:
        return _err(name, args, f"参数错误: {exc}")
