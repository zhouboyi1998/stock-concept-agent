"""双均线回测引擎（S1-D 最小版）。

策略与规则（对齐 PLAN 5.1）：
- 策略 ma_cross(fast, slow)：收盘后 MA(fast) > MA(slow) 记为「多头目标仓位」，
  否则「空头目标仓位」；两条均线任一不足窗口（NaN）期间不动作；
- 执行 T+1：按**前一交易日收盘**确定的目标仓位，次日**开盘价**调仓；
- A 股约束最小建模：
    * 开盘价 ≥ 涨停价 → 买不进（次日继续尝试，信号自然顺延）；
    * 开盘价 ≤ 跌停价 → 卖不出（次日继续尝试）；
    * 涨跌停幅度按代码板：30/68 开头 20%，4/8 开头 30%，其余 10%；
    * 全仓进出，买入按 100 股（一手）取整，资金不足一手则放弃；
- 费用：佣金 0.025%（双向）+ 印花税 0.05%（仅卖出）；未建模最低 5 元佣金（E2 精细化）；
- 输出：净值曲线（初始资金 = 1）、回撤曲线、交易明细、绩效指标；
- 期末未平仓的持仓按最后一根收盘价估值（计入净值），不计入胜率分母。

口径：不复权日线。后移（E2）：滑点、停牌日精细化、ST 标记、多股票组合、参数寻优。
"""
from __future__ import annotations

import pandas as pd

from src.analytics.indicators import sma
from src.analytics.metrics import drawdown_series, performance
from src.storage import query as market_query
from src.storage import store

COMMISSION_RATE = 0.00025   # 佣金：万 2.5（买卖双向）
STAMP_TAX_RATE = 0.0005     # 印花税：万 5（仅卖出）
_LOT = 100                  # A 股一手 100 股

STRATEGIES = ("ma_cross",)


def limit_pct_of(code: str) -> float:
    """按代码前缀取涨跌停幅度：创业板/科创板 20%，北交所 30%，主板 10%。"""
    if code.startswith(("30", "68")):
        return 0.20
    if code.startswith(("4", "8")):
        return 0.30
    return 0.10


def run_ma_cross(
    df: pd.DataFrame,
    fast: int = 5,
    slow: int = 20,
    start: str | None = None,
    end: str | None = None,
    initial_cash: float = 100_000.0,
    limit_pct: float = 0.10,
) -> dict:
    """双均线回测核心（纯函数，便于单测注入合成 K 线）。

    Args:
        df: 单股票日线（date 升序，含 open/close/preclose）。
        fast/slow: 均线窗口，要求 2 ≤ fast < slow。
        start/end: 回测区间（YYYY-MM-DD，含端点）；start 之前的数据仅用于 MA 预热。
        initial_cash: 初始资金（元）。
        limit_pct: 涨跌停幅度（0.10/0.20/0.30），用于一字板过滤。

    Returns:
        dict: {"metrics": ..., "equity": [{date, nav, drawdown}], "trades": [...]}
    """
    if fast < 2 or slow < 3 or fast >= slow:
        raise ValueError("参数要求 2 ≤ fast < slow")
    if initial_cash <= 0:
        raise ValueError("initial_cash 必须为正数")

    df = df.dropna(subset=["date", "open", "close"]).sort_values("date").reset_index(drop=True)
    if end:
        df = df[df["date"] <= pd.Timestamp(end)].reset_index(drop=True)
    if df.empty:
        raise ValueError("区间内无有效日线数据")

    ma_fast = sma(df["close"], fast)
    ma_slow = sma(df["close"], slow)
    regime = [
        None if pd.isna(f) or pd.isna(s) else (1 if f > s else 0)
        for f, s in zip(ma_fast, ma_slow)
    ]

    # 回测起点：start 之后第一根；其前一根的趋势用于确定首日开盘的目标仓位
    start_idx = 0
    if start:
        starts = df.index[df["date"] >= pd.Timestamp(start)]
        if len(starts) == 0:
            raise ValueError("区间内无有效日线数据")
        start_idx = int(starts[0])

    cash = float(initial_cash)
    shares = 0
    buy_cost = 0.0                    # 本轮买入总支出（含佣金），用于轮次盈亏
    round_pnls: list[float] = []      # 已平仓轮次净盈亏（元）
    trades: list[dict] = []
    navs: list[float] = []
    dates: list[str] = []

    prev_target = regime[start_idx - 1] if start_idx > 0 else None

    for i in range(start_idx, len(df)):
        row = df.iloc[i]
        price_open = float(row["open"])
        preclose = row["preclose"] if "preclose" in df.columns else None
        preclose = float(row["close"]) if preclose is None or pd.isna(preclose) else float(preclose)

        # 1) 开盘：执行前一交易日收盘确定的目标仓位（T+1）
        if prev_target == 1 and shares == 0:
            limit_up = round(preclose * (1 + limit_pct), 2)
            if price_open < limit_up - 0.001:                 # 未一字涨停 → 可买
                lots = int(cash / (1 + COMMISSION_RATE) / price_open / _LOT)
                if lots > 0:
                    shares = lots * _LOT
                    amount = shares * price_open
                    fee = amount * COMMISSION_RATE
                    cash -= amount + fee
                    buy_cost = amount + fee
                    trades.append({
                        "date": row["date"].strftime("%Y-%m-%d"),
                        "side": "buy",
                        "price": round(price_open, 2),
                        "shares": shares,
                        "amount": round(amount, 2),
                        "fee": round(fee, 2),
                        "cash_after": round(cash, 2),
                    })
        elif prev_target == 0 and shares > 0:
            limit_down = round(preclose * (1 - limit_pct), 2)
            if price_open > limit_down + 0.001:               # 未一字跌停 → 可卖
                amount = shares * price_open
                fee = amount * (COMMISSION_RATE + STAMP_TAX_RATE)
                cash += amount - fee
                round_pnls.append((amount - fee) - buy_cost)
                trades.append({
                    "date": row["date"].strftime("%Y-%m-%d"),
                    "side": "sell",
                    "price": round(price_open, 2),
                    "shares": shares,
                    "amount": round(amount, 2),
                    "fee": round(fee, 2),
                    "cash_after": round(cash, 2),
                })
                shares = 0
                buy_cost = 0.0

        # 2) 收盘：用今日趋势更新明日目标仓位（均线不足窗口时保持上一目标）
        if regime[i] is not None:
            prev_target = regime[i]

        # 3) 收盘净值（期末持仓按收盘价估值）
        navs.append((cash + shares * float(row["close"])) / initial_cash)
        dates.append(row["date"].strftime("%Y-%m-%d"))

    nav_series = pd.Series(navs, dtype=float)
    metrics = performance(nav_series, round_pnls)
    metrics["start_date"] = dates[0]
    metrics["end_date"] = dates[-1]

    drawdowns = drawdown_series(nav_series)
    equity = [
        {"date": d, "nav": round(n, 6), "drawdown": round(float(dd), 4)}
        for d, n, dd in zip(dates, nav_series, drawdowns)
    ]

    return {"metrics": metrics, "equity": equity, "trades": trades}


def run(
    code: str,
    strategy: str = "ma_cross",
    fast: int = 5,
    slow: int = 20,
    start: str | None = None,
    end: str | None = None,
    initial_cash: float = 100_000.0,
) -> dict:
    """对外门面：加载数据 → 执行策略 → 附元信息（名称/口径说明）。"""
    if strategy not in STRATEGIES:
        raise ValueError(f"未知策略: {strategy}；可用: {list(STRATEGIES)}")

    df = store.load_stock_daily(code)
    if df is None or df.empty:
        raise ValueError(f"未找到股票 {code} 的日线数据")

    result = run_ma_cross(
        df,
        fast=fast,
        slow=slow,
        start=start,
        end=end,
        initial_cash=initial_cash,
        limit_pct=limit_pct_of(code),
    )
    name = market_query._stock_names().get(code, "未知")
    return {
        "code": code,
        "name": name,
        "strategy": strategy,
        "fast": fast,
        "slow": slow,
        "initial_cash": initial_cash,
        "note": (
            "不复权日线 · MA 交叉信号次日开盘成交（T+1） · 涨停不买/跌停不卖自动顺延 · "
            "佣金万2.5（双向）+ 印花税0.05%（卖出） · 期末持仓按收盘价估值"
        ),
        **result,
    }
