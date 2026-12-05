"""技术指标计算（S1-A）：全部 pandas 向量化实现，无额外依赖。

口径说明（对齐国内行情软件常用口径）：
- MA(n)：简单移动平均 close.rolling(n).mean()
- EMA(n)：指数移动平均 close.ewm(span=n, adjust=False).mean()
- MACD(12,26,9)：DIF = EMA12 - EMA26；DEA = EMA(DIF, 9)；HIST = 2 * (DIF - DEA)
- RSI(n)：Wilder 平滑，等价国内软件 SMA(X, n, 1) 口径；全涨=100，全跌=0
- 量比：当日成交量 / 前 5 日均量（不含当日）
- 动量：close / close.shift(n) - 1（小数，0.05 表示 +5%）
- 年化波动率：日收益率 rolling(n).std() * sqrt(252)

输入 DataFrame 约定（storage.store.load_stock_daily 的返回结构）：
    date, open, high, low, close, preclose, volume, amount, turnover, pct_chg
输出为输入副本 + 指标列；数据不足（预热期）的位置为 NaN。

注意：当前日线为**不复权**口径，除权除息日附近动量/波动率会被价格断层影响，
复权因子补回（E1）后此模块无需改动——调用方传入复权后价格即可。
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252


# ---------------- 基础序列计算 ----------------


def sma(series: pd.Series, window: int) -> pd.Series:
    """简单移动平均：前 window-1 行为 NaN。"""
    return series.rolling(window, min_periods=window).mean()


def ema(series: pd.Series, span: int) -> pd.Series:
    """指数移动平均（adjust=False，首值即起点，与行情软件递推口径一致）。"""
    return series.ewm(span=span, adjust=False).mean()


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    """MACD：返回 dif / dea / macd_hist 三列（HIST 取国内软件 2 倍口径）。"""
    dif = ema(close, fast) - ema(close, slow)
    dea = ema(dif, signal)
    hist = 2 * (dif - dea)
    return pd.DataFrame({"dif": dif, "dea": dea, "macd_hist": hist})


def rsi(close: pd.Series, window: int = 14) -> pd.Series:
    """RSI：Wilder 平滑（等价国内 SMA(X,n,1)）。

    边界：区间内全涨 → 100；全跌 → 0；价格完全横盘（无波动）→ NaN。
    首行因 diff 为 NaN，输出 NaN。
    """
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / window, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / window, adjust=False).mean()
    rs = avg_gain / avg_loss
    out = 100.0 - 100.0 / (1.0 + rs)
    out = out.mask(avg_loss == 0, 100.0)      # 只涨不跌
    out = out.mask(avg_gain == 0, 0.0)        # 只跌不涨
    out = out.mask((avg_gain == 0) & (avg_loss == 0), np.nan)  # 横盘无波动
    return out


def volume_ratio(volume: pd.Series, window: int = 5) -> pd.Series:
    """量比：当日成交量 / 前 window 日均量（不含当日，前 window 日不足为 NaN）。"""
    base = volume.shift(1).rolling(window, min_periods=window).mean()
    return volume / base


def momentum(close: pd.Series, window: int) -> pd.Series:
    """动量：window 日收益率（小数）。"""
    return close / close.shift(window) - 1.0


def annual_volatility(close: pd.Series, window: int) -> pd.Series:
    """年化波动率：日收益率滚动标准差（样本 ddof=1）× sqrt(252)。"""
    ret = close.pct_change()
    return ret.rolling(window, min_periods=window).std() * np.sqrt(TRADING_DAYS_PER_YEAR)


# ---------------- 指标注册表（供筛选器 fields 接口复用） ----------------


@dataclass(frozen=True)
class IndicatorSpec:
    """指标元信息：列名、中文名、计算函数（输入整张日线表，输出序列）。"""

    name: str
    cn: str
    calc: Callable[[pd.DataFrame], pd.Series]


INDICATORS: dict[str, IndicatorSpec] = {
    # 均线族
    "ma5": IndicatorSpec("ma5", "MA5", lambda df: sma(df["close"], 5)),
    "ma10": IndicatorSpec("ma10", "MA10", lambda df: sma(df["close"], 10)),
    "ma20": IndicatorSpec("ma20", "MA20", lambda df: sma(df["close"], 20)),
    "ma60": IndicatorSpec("ma60", "MA60", lambda df: sma(df["close"], 60)),
    "ema12": IndicatorSpec("ema12", "EMA12", lambda df: ema(df["close"], 12)),
    "ema26": IndicatorSpec("ema26", "EMA26", lambda df: ema(df["close"], 26)),
    # MACD
    "dif": IndicatorSpec("dif", "MACD DIF", lambda df: macd(df["close"])["dif"]),
    "dea": IndicatorSpec("dea", "MACD DEA", lambda df: macd(df["close"])["dea"]),
    "macd_hist": IndicatorSpec("macd_hist", "MACD 柱", lambda df: macd(df["close"])["macd_hist"]),
    # RSI
    "rsi6": IndicatorSpec("rsi6", "RSI6", lambda df: rsi(df["close"], 6)),
    "rsi14": IndicatorSpec("rsi14", "RSI14", lambda df: rsi(df["close"], 14)),
    # 量能
    "vol_ma5": IndicatorSpec("vol_ma5", "5日均量", lambda df: sma(df["volume"], 5)),
    "vol_ma10": IndicatorSpec("vol_ma10", "10日均量", lambda df: sma(df["volume"], 10)),
    "volume_ratio": IndicatorSpec("volume_ratio", "量比", lambda df: volume_ratio(df["volume"])),
    # 动量
    "ret5": IndicatorSpec("ret5", "5日涨跌幅", lambda df: momentum(df["close"], 5)),
    "ret20": IndicatorSpec("ret20", "20日涨跌幅", lambda df: momentum(df["close"], 20)),
    "ret60": IndicatorSpec("ret60", "60日涨跌幅", lambda df: momentum(df["close"], 60)),
    # 波动率
    "volatility20": IndicatorSpec("volatility20", "20日年化波动率", lambda df: annual_volatility(df["close"], 20)),
    "volatility60": IndicatorSpec("volatility60", "60日年化波动率", lambda df: annual_volatility(df["close"], 60)),
}


# ---------------- 对外主入口 ----------------


def compute_indicators(df: pd.DataFrame, names: list[str] | None = None) -> pd.DataFrame:
    """在日线 DataFrame 副本上追加指标列。

    Args:
        df: 单股票日线（至少含 close；量能类指标另需 volume），按日期升序。
        names: 需要计算的指标名列表；None 表示全部。可按需传子集避免多余计算。

    Returns:
        新 DataFrame（不改动输入），包含原始列 + 指标列。

    Raises:
        KeyError: 指定的指标名不存在。
    """
    if names is None:
        names = list(INDICATORS)
    unknown = [n for n in names if n not in INDICATORS]
    if unknown:
        raise KeyError(f"未知指标: {unknown}；可用: {list(INDICATORS)}")

    out = df.copy()
    for name in names:
        out[name] = INDICATORS[name].calc(out)
    return out


def latest_values(df: pd.DataFrame, names: list[str] | None = None) -> dict[str, float | None]:
    """计算指标并返回最后一行的值（NaN → None），供筛选器/接口 JSON 序列化。"""
    cols = list(INDICATORS) if names is None else names
    if df.empty:
        return {c: None for c in cols}
    out = compute_indicators(df, cols)
    last = out.iloc[-1]
    return {c: (None if pd.isna(last[c]) else float(last[c])) for c in cols}
