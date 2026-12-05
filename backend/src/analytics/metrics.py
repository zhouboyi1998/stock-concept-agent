"""回测绩效指标（S1-D）：纯函数，输入净值序列与平仓轮次盈亏。

口径说明：
- 净值序列以初始资金为 1（首日为回测区间第一个交易日收盘后）；
- 总收益 = 期末净值 - 1；
- 年化收益 = 期末净值^(252/交易日数) - 1（不足 2 个交易日不计算）；
- 最大回撤 = 净值相对历史最高点的最大跌幅（≤0 小数，如 -0.12 表示 -12%）；
- 夏普比率 = 日收益均值 / 日收益标准差 × √252（无风险利率取 0，样本标准差 ddof=1）；
- 胜率 = 盈利轮次 / 已平仓轮次（无平仓轮次为 None）；
- 交易次数 = 已平仓轮次（完整买入→卖出配对），期末未平仓不计入。
"""
from __future__ import annotations

import math

import pandas as pd

TRADING_DAYS_PER_YEAR = 252


def _f(x, nd: int = 4):
    """NaN/None 安全四舍五入，保证 JSON 里是 null 而不是 NaN。"""
    try:
        if x is None:
            return None
        v = float(x)
        if math.isnan(v) or math.isinf(v):
            return None
    except (TypeError, ValueError):
        return None
    return round(v, nd)


def drawdown_series(nav: pd.Series) -> pd.Series:
    """回撤序列：nav / 历史最高净值 - 1（≤0 小数）。"""
    return nav / nav.cummax() - 1.0


def performance(nav: pd.Series, round_pnls: list[float]) -> dict:
    """汇总绩效指标。

    Args:
        nav: 每日净值（初始资金 = 1），按日期升序，至少 1 个点。
        round_pnls: 已平仓轮次的净盈亏（元，正=盈利），用于胜率与交易次数。

    Returns:
        dict: final_nav / total_return / annual_return / max_drawdown /
              sharpe / win_rate / trade_count / days（小数口径）。
    """
    if nav.empty:
        raise ValueError("净值序列为空")

    days = len(nav)
    final_nav = float(nav.iloc[-1])
    total_return = final_nav - 1.0

    annual_return = None
    if days >= 2 and final_nav > 0:
        annual_return = final_nav ** (TRADING_DAYS_PER_YEAR / days) - 1.0

    max_drawdown = float(drawdown_series(nav).min())

    sharpe = None
    if days >= 3:
        ret = nav.pct_change().dropna()
        std = ret.std()
        if std is not None and std > 0:  # NaN > 0 为 False，天然跳过
            sharpe = float(ret.mean() / std * math.sqrt(TRADING_DAYS_PER_YEAR))

    win_rate = None
    trade_count = len(round_pnls)
    if trade_count > 0:
        win_rate = sum(1 for p in round_pnls if p > 0) / trade_count

    return {
        "final_nav": _f(final_nav, 6),
        "total_return": _f(total_return, 6),
        "annual_return": _f(annual_return, 4),
        "max_drawdown": _f(max_drawdown, 4),
        "sharpe": _f(sharpe, 2),
        "win_rate": _f(win_rate, 4),
        "trade_count": trade_count,
        "days": days,
    }
