"""回测引擎单测（S1-D）：合成 K 线手算对照。

价格序列设计（fast=3, slow=5，20 根，open 默认恒为 10 便于手算）：
    close = [10]*5 + [9]*5 + [10,11,12,13,13] + [12,11,10,9,9]
    - idx10 收盘 MA3(9.333) > MA5(9.2) → 金叉确认；
    - idx11 开盘买入（T+1）：买价 10，9900 股，佣金 24.75，剩余现金 975.25；
    - idx16 收盘 MA3(12) < MA5(12.2) → 死叉确认；
    - idx17 开盘卖出：卖价 10，佣金+印花税 74.25，期末现金 99901；
    - 轮次盈亏 = 98925.75 - 99024.75 = -99 元；净值峰值 1.2967525（idx13/14 收盘 13）。
"""
import pandas as pd
import pytest

from src.analytics import backtest, metrics

CLOSE = [10.0] * 5 + [9.0] * 5 + [10.0, 11.0, 12.0, 13.0, 13.0] + [12.0, 11.0, 10.0, 9.0, 9.0]
DATES = pd.date_range("2026-01-05", periods=20, freq="B")


def make_df(open_prices: list[float] | None = None, close_prices: list[float] = CLOSE) -> pd.DataFrame:
    """合成日线：open 默认全 10；preclose = 前一日 close（首根用自身）。"""
    close = pd.Series(close_prices, dtype=float)
    open_s = pd.Series(open_prices, dtype=float) if open_prices is not None else pd.Series([10.0] * len(close))
    preclose = close.shift(1).fillna(close.iloc[0])
    return pd.DataFrame({
        "date": DATES[: len(close)],
        "open": open_s,
        "close": close,
        "preclose": preclose,
    })


# ---------------- 交易与费用 ----------------


def test_金叉买入死叉卖出_T加1次日开盘成交():
    out = backtest.run_ma_cross(make_df(), fast=3, slow=5)
    trades = out["trades"]
    assert [t["side"] for t in trades] == ["buy", "sell"]
    # 信号 idx10 收盘确认 → idx11 开盘成交；死叉 idx16 → idx17 卖出
    assert trades[0]["date"] == DATES[11].strftime("%Y-%m-%d")
    assert trades[1]["date"] == DATES[17].strftime("%Y-%m-%d")
    assert trades[0]["price"] == 10.0 and trades[1]["price"] == 10.0


def test_费用与份额手算对照():
    out = backtest.run_ma_cross(make_df(), fast=3, slow=5)
    buy, sell = out["trades"]
    # 买入：现金 100000 / 1.00025 / 10 → 99 手 = 9900 股
    assert buy["shares"] == 9900
    assert buy["amount"] == pytest.approx(99000.0)
    assert buy["fee"] == pytest.approx(24.75)            # 99000 × 0.025%
    assert buy["cash_after"] == pytest.approx(975.25)
    # 卖出：佣金 24.75 + 印花税 49.5 = 74.25
    assert sell["amount"] == pytest.approx(99000.0)
    assert sell["fee"] == pytest.approx(74.25)           # 99000 × (0.025% + 0.05%)
    assert sell["cash_after"] == pytest.approx(99901.0)


def test_绩效与最大回撤手算对照():
    out = backtest.run_ma_cross(make_df(), fast=3, slow=5)
    m = out["metrics"]
    assert m["days"] == 20
    assert m["final_nav"] == pytest.approx(0.99901, abs=1e-6)
    assert m["total_return"] == pytest.approx(-0.00099, abs=1e-6)
    assert m["trade_count"] == 1
    assert m["win_rate"] == 0.0                          # 唯一轮次亏损
    assert m["max_drawdown"] == pytest.approx(0.99901 / 1.2967525 - 1, abs=1e-4)
    assert m["start_date"] == DATES[0].strftime("%Y-%m-%d")
    assert m["end_date"] == DATES[-1].strftime("%Y-%m-%d")
    assert len(out["equity"]) == 20


def test_净值曲线与回撤序列():
    out = backtest.run_ma_cross(make_df(), fast=3, slow=5)
    equity = out["equity"]
    assert equity[0]["nav"] == pytest.approx(1.0)        # idx0 空仓
    # idx13 收盘 13 → 峰值
    assert equity[13]["nav"] == pytest.approx(1.2967525, abs=1e-5)
    assert equity[13]["drawdown"] == 0.0
    # 期末空仓 → 净值恒为 0.99901
    assert equity[-1]["nav"] == pytest.approx(0.99901, abs=1e-6)
    assert equity[-1]["drawdown"] == pytest.approx(0.99901 / 1.2967525 - 1, abs=1e-4)


# ---------------- 涨跌停与顺延 ----------------


def test_涨停不买_次日顺延成交():
    open_p = [10.0] * 20
    open_p[11] = 11.0    # preclose=10 → 涨停价 11，一字板买不进
    out = backtest.run_ma_cross(make_df(open_p), fast=3, slow=5)
    buy = out["trades"][0]
    assert buy["date"] == DATES[12].strftime("%Y-%m-%d")   # 顺延到 idx12
    assert buy["price"] == 10.0


def test_跌停不卖_次日顺延成交():
    open_p = [10.0] * 20
    open_p[17] = 9.9     # preclose=11 → 跌停价 9.9，卖不出
    out = backtest.run_ma_cross(make_df(open_p), fast=3, slow=5)
    sell = out["trades"][1]
    assert sell["date"] == DATES[18].strftime("%Y-%m-%d")  # 顺延到 idx18


def test_涨跌停幅度按板块():
    assert backtest.limit_pct_of("600519") == 0.10
    assert backtest.limit_pct_of("000001") == 0.10
    assert backtest.limit_pct_of("300750") == 0.20
    assert backtest.limit_pct_of("688981") == 0.20
    assert backtest.limit_pct_of("830799") == 0.30


# ---------------- 区间与边界 ----------------


def test_start区间_预热与首日建仓():
    # start=idx13：昨日 regime=1 → 首日开盘即买入；区间 7 个交易日
    out = backtest.run_ma_cross(make_df(), fast=3, slow=5, start=DATES[13].strftime("%Y-%m-%d"))
    assert out["metrics"]["days"] == 7
    assert out["metrics"]["start_date"] == DATES[13].strftime("%Y-%m-%d")
    assert out["trades"][0]["date"] == DATES[13].strftime("%Y-%m-%d")
    assert [t["side"] for t in out["trades"]] == ["buy", "sell"]   # idx17 卖出仍在区间内


def test_end截断_期末持仓按收盘估值():
    out = backtest.run_ma_cross(make_df(), fast=3, slow=5, end=DATES[15].strftime("%Y-%m-%d"))
    m = out["metrics"]
    assert m["days"] == 16
    assert len(out["trades"]) == 1                        # 只有买入，未平仓
    assert m["trade_count"] == 0 and m["win_rate"] is None
    assert m["final_nav"] == pytest.approx((975.25 + 9900 * 12.0) / 100000, abs=1e-6)


def test_参数校验_预热不足():
    df = make_df()
    with pytest.raises(ValueError):
        backtest.run_ma_cross(df, fast=5, slow=5)
    with pytest.raises(ValueError):
        backtest.run_ma_cross(df, fast=6, slow=5)
    with pytest.raises(ValueError):
        backtest.run_ma_cross(df, initial_cash=0)
    # 只有 3 根 K 线，slow=5 预热不足 → 无交易但正常返回
    out = backtest.run_ma_cross(df.head(3), fast=3, slow=5)
    assert out["trades"] == []
    assert out["metrics"]["trade_count"] == 0


# ---------------- run() 门面 ----------------


def test_run门面_元信息与名称(monkeypatch):
    monkeypatch.setattr(backtest.store, "load_stock_daily", lambda code: make_df())
    monkeypatch.setattr(backtest.market_query, "_stock_names", lambda: {"600519": "贵州茅台"})
    out = backtest.run("600519", fast=3, slow=5)
    assert out["code"] == "600519" and out["name"] == "贵州茅台"
    assert out["strategy"] == "ma_cross"
    assert "不复权" in out["note"] and "T+1" in out["note"]
    assert len(out["equity"]) == 20


def test_run_未知策略与无数据(monkeypatch):
    monkeypatch.setattr(backtest.store, "load_stock_daily", lambda code: None)
    with pytest.raises(ValueError, match="未知策略"):
        backtest.run("600519", strategy="nope")
    with pytest.raises(ValueError, match="未找到股票"):
        backtest.run("999999")


# ---------------- metrics 独立单测 ----------------


def test_performance手算对照():
    nav = pd.Series([1.0, 1.1, 0.99, 1.21])
    out = metrics.performance(nav, [100.0, -50.0, 20.0])
    assert out["days"] == 4
    assert out["final_nav"] == pytest.approx(1.21)
    assert out["total_return"] == pytest.approx(0.21)
    assert out["annual_return"] == pytest.approx(1.21 ** (252 / 4) - 1, rel=1e-3)
    assert out["max_drawdown"] == pytest.approx(-0.1, abs=1e-4)      # 0.99/1.1-1
    assert out["win_rate"] == pytest.approx(2 / 3, abs=1e-4)
    assert out["trade_count"] == 3
    ret = nav.pct_change().dropna()
    expect_sharpe = ret.mean() / ret.std() * (252 ** 0.5)
    assert out["sharpe"] == pytest.approx(expect_sharpe, rel=1e-2)


def test_performance边界():
    one = metrics.performance(pd.Series([1.0]), [])
    assert one["annual_return"] is None      # 不足 2 日不年化
    assert one["sharpe"] is None             # 不足 3 日不计算
    assert one["win_rate"] is None and one["trade_count"] == 0
    assert one["max_drawdown"] == 0.0
    with pytest.raises(ValueError):
        metrics.performance(pd.Series(dtype=float), [])
