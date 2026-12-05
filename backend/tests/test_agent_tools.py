"""Agent 工具层单测（S2-A）：注册表 / 参数校验 + 本地数据冒烟。

- 结构类测试无数据依赖，始终运行；
- 数据类测试依赖 backend/data 本地 parquet，缺失时自动 skip；
- 断言以结构与口径为主，不绑定具体数值（行情随时间更新）。
"""
import pytest

from src.agent import tools
from src.config import STOCK_DAILY_DIR, STOCK_LIST_FILE

HAS_SAMPLE = (STOCK_DAILY_DIR / "600519.parquet").exists()
HAS_LIST = STOCK_LIST_FILE.exists()

needs_sample = pytest.mark.skipif(not HAS_SAMPLE, reason="缺少 600519 本地日线数据")
needs_list = pytest.mark.skipif(not HAS_LIST, reason="缺少股票列表数据")


# ---------------- 注册表与分发（无数据依赖） ----------------


def test_registry_has_six_tools():
    assert set(tools.TOOL_SPECS) == {
        "search_stock",
        "get_quote",
        "calc_indicators",
        "screen_stocks",
        "run_backtest",
        "get_market_overview",
    }


def test_tool_catalog_matches_registry():
    catalog = tools.tool_catalog()
    assert [c["name"] for c in catalog] == list(tools.TOOL_SPECS)
    assert all(c["desc"] for c in catalog)


def test_screen_desc_lists_legal_fields():
    """筛选工具描述必须带字段清单，否则规划器会臆造 turnover_rate 之类的名字。"""
    desc = tools.TOOL_SPECS["screen_stocks"]["desc"]
    assert "turnover(换手率)" in desc
    assert "ma60(" in desc


def test_unknown_tool_returns_error():
    res = tools.call_tool("no_such_tool", {})
    assert res["ok"] is False
    assert "未知工具" in res["error"]


def test_bad_args_returns_error():
    res = tools.call_tool("search_stock", {"wrong": 1})
    assert res["ok"] is False
    assert "参数错误" in res["error"]


def test_screen_stocks_rejects_empty_conditions():
    res = tools.screen_stocks([])
    assert res["ok"] is False
    assert "conditions" in res["error"]


def test_get_quote_missing_code():
    res = tools.get_quote("999999")
    assert res["ok"] is False
    assert "本地无" in res["error"]


# ---------------- 本地数据冒烟 ----------------


@needs_list
def test_search_stock_real_data():
    res = tools.search_stock("茅台")
    assert res["ok"] is True
    codes = [i["code"] for i in res["data"]["items"]]
    assert "600519" in codes
    assert "不复权" in res["data_quality"]


@needs_sample
def test_get_quote_real_data():
    res = tools.get_quote("600519", tail=5)
    assert res["ok"] is True
    assert len(res["data"]["recent_bars"]) == 5
    assert res["data"]["info"]["rows"] > 0
    assert res["data"]["info"]["close"] > 0
    assert "不复权" in res["data_quality"]


@needs_sample
def test_calc_indicators_real_data():
    res = tools.calc_indicators("600519", ["ma20", "rsi14"])
    assert res["ok"] is True
    assert set(res["data"]["values"]) == {"ma20", "rsi14"}
    assert res["data"]["values"]["ma20"] > 0
    assert "ma60" in res["data"]["available"]


@needs_sample
def test_calc_indicators_unknown_field():
    res = tools.calc_indicators("600519", ["nope"])
    assert res["ok"] is False
    assert "未知指标" in res["error"]


@needs_sample
def test_run_backtest_real_data():
    res = tools.run_backtest("600519", fast=5, slow=20, initial_cash=1_000_000)
    assert res["ok"] is True
    metrics = res["data"]["metrics"]
    assert metrics["days"] > 0
    assert "start_date" in metrics and "end_date" in metrics
    assert "T+1" in res["data"]["note"]
    # 明细裁剪：至多 20 条尾部交易
    assert len(res["data"]["recent_trades"]) <= 20


@needs_sample
def test_run_backtest_bad_params():
    # fast >= slow 由引擎参数校验拦截
    res = tools.run_backtest("600519", fast=20, slow=5)
    assert res["ok"] is False
