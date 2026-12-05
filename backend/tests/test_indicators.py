"""指标模块单测（S1-A）：对照手算值验证口径，防止实现漂移。"""
import numpy as np
import pandas as pd
import pytest

from src.analytics import indicators as ind


def _daily(closes, volumes=None) -> pd.DataFrame:
    """构造最小日线 DataFrame（字段与 storage 返回值一致）。"""
    n = len(closes)
    preclose = [closes[0], *closes[:-1]] if n else []
    return pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=n, freq="D"),
            "open": closes,
            "high": closes,
            "low": closes,
            "close": closes,
            "preclose": preclose,
            "volume": volumes if volumes is not None else [1000.0] * n,
            "amount": [1e6] * n,
            "turnover": [1.0] * n,
            "pct_chg": [0.0] * n,
        }
    )


# ---------------- 基础序列 ----------------


def test_sma_窗口预热与均值():
    s = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    out = ind.sma(s, 3)
    assert np.isnan(out.iloc[0]) and np.isnan(out.iloc[1])
    assert out.iloc[2] == pytest.approx(2.0)   # (1+2+3)/3
    assert out.iloc[4] == pytest.approx(4.0)   # (3+4+5)/3


def test_ema_adjust_false_递推():
    # span=3 → alpha = 2/(3+1) = 0.5，逐值手算递推
    s = pd.Series([1.0, 2.0, 3.0, 4.0])
    out = ind.ema(s, 3)
    assert out.tolist() == pytest.approx([1.0, 1.5, 2.25, 3.125])


def test_macd_恒等关系():
    close = pd.Series(np.linspace(10.0, 20.0, 40))
    m = ind.macd(close)
    assert np.allclose(m["dif"], ind.ema(close, 12) - ind.ema(close, 26))
    assert np.allclose(m["dea"], ind.ema(m["dif"], 9))
    # 国内软件口径：柱 = 2 * (DIF - DEA)
    assert np.allclose(m["macd_hist"], 2 * (m["dif"] - m["dea"]))


def test_rsi_全涨为100_全跌为0_横盘为NaN():
    up = pd.Series(np.arange(1.0, 30.0))
    assert ind.rsi(up, 14).iloc[-1] == pytest.approx(100.0)

    down = pd.Series(np.arange(30.0, 1.0, -1))
    assert ind.rsi(down, 14).iloc[-1] == pytest.approx(0.0)

    flat = pd.Series([10.0] * 30)
    assert np.isnan(ind.rsi(flat, 14).iloc[-1])


def test_volume_ratio_不含当日口径():
    vol = pd.Series([1000.0] * 5 + [2000.0])
    out = ind.volume_ratio(vol, 5)
    assert np.isnan(out.iloc[4])                          # 前 5 日不足
    assert out.iloc[5] == pytest.approx(2.0)              # 2000 / mean(前5日=1000)


def test_momentum_窗口收益():
    close = pd.Series([10.0] * 5 + [11.0])
    out = ind.momentum(close, 5)
    assert np.isnan(out.iloc[4])
    assert out.iloc[5] == pytest.approx(0.1)


def test_annual_volatility_手算对照():
    # close: 100 → 110 (+10%) → 99 (-10%)
    # window=2 时最后一行 std([0.1, -0.1], ddof=1) = sqrt(0.02)
    close = pd.Series([100.0, 110.0, 99.0])
    out = ind.annual_volatility(close, 2)
    assert out.iloc[2] == pytest.approx(np.sqrt(0.02) * np.sqrt(252))


# ---------------- 主入口 ----------------


def test_compute_indicators_全量与不修改输入():
    df = _daily(np.linspace(10.0, 30.0, 80), volumes=np.linspace(1000.0, 5000.0, 80))
    before = list(df.columns)

    out = ind.compute_indicators(df)

    assert list(df.columns) == before                     # 输入未被追加列
    assert len(out) == len(df)
    assert set(ind.INDICATORS).issubset(out.columns)
    # 80 行数据足够覆盖最长窗口（60 日）的预热
    assert not pd.isna(out["volatility60"].iloc[-1])
    assert not pd.isna(out["ma60"].iloc[-1])


def test_compute_indicators_子集与未知指标():
    df = _daily(np.linspace(10.0, 30.0, 30))
    out = ind.compute_indicators(df, ["ma5", "rsi14"])
    assert "ma5" in out.columns and "rsi14" in out.columns
    assert "ma20" not in out.columns

    with pytest.raises(KeyError):
        ind.compute_indicators(df, ["no_such_indicator"])


def test_latest_values_数值与None():
    df = _daily(np.linspace(10.0, 30.0, 80), volumes=np.linspace(1000.0, 5000.0, 80))
    vals = ind.latest_values(df, ["ma5", "rsi14"])
    assert set(vals) == {"ma5", "rsi14"}
    assert isinstance(vals["ma5"], float) and vals["ma5"] > 0

    short = _daily([10.0, 11.0, 12.0])
    vals = ind.latest_values(short, ["ret60"])
    assert vals["ret60"] is None                          # 数据不足 → None


def test_latest_values_空表():
    empty = _daily([])
    assert ind.latest_values(empty) == {c: None for c in ind.INDICATORS}
