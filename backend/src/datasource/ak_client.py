"""多数据源封装：新浪 -> BaoStock -> 东方财富，自动切换 + 限频 + 重试。

对外接口：
- fetch_trade_calendar()                    交易日历（新浪）
- fetch_stock_list()                        全 A 股票列表（交易所官网）
- fetch_stock_daily(code, start, end)       不复权日线（多源自动切换）
- fetch_stock_snapshot()                    全市场实时快照（东财 -> 新浪）

统一日线字段（不复权）：
    date, open, high, low, close, preclose,
    volume(股), amount(元), turnover(%), pct_chg(%)
"""
from __future__ import annotations

import atexit
import threading
import time

import akshare as ak
import baostock as bs
import pandas as pd
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential

from src.config import MAX_RETRIES, REQUEST_INTERVAL

STANDARD_COLS = [
    "date", "open", "high", "low", "close", "preclose",
    "volume", "amount", "turnover", "pct_chg",
]


# ---------------------------------------------------------------- 基础工具
class RateLimiter:
    """线程安全的全局限频器：保证任意两次请求间隔不小于 min_interval。"""

    def __init__(self, min_interval: float = REQUEST_INTERVAL):
        self.min_interval = min_interval
        self._lock = threading.Lock()
        self._last_ts = 0.0

    def wait(self) -> None:
        with self._lock:
            delta = time.monotonic() - self._last_ts
            if delta < self.min_interval:
                time.sleep(self.min_interval - delta)
            self._last_ts = time.monotonic()


_limiter = RateLimiter()


@retry(stop=stop_after_attempt(MAX_RETRIES),
       wait=wait_exponential(multiplier=1, min=1, max=10),
       reraise=True)
def _call(func, *args, **kwargs) -> pd.DataFrame:
    _limiter.wait()
    df = func(*args, **kwargs)
    if df is None or df.empty:
        raise ValueError(f"{func.__name__} 返回空数据（args={args} kwargs={kwargs}）")
    return df


def to_sina_symbol(code: str) -> str:
    """A股代码 -> 新浪格式：600000 -> sh600000 / 000001 -> sz000001 / 430047 -> bj430047"""
    first = code[0]
    prefix = {"6": "sh", "0": "sz", "3": "sz"}.get(first)
    if prefix is None:
        prefix = "bj" if first in "489" else "sh"
    return f"{prefix}{code}"


def to_bs_code(code: str) -> str:
    """A股代码 -> BaoStock 格式：600000 -> sh.600000"""
    return f"{to_sina_symbol(code)[:2]}.{code}"


def _yyyymmdd_to_date(s: str) -> str:
    return f"{s[:4]}-{s[4:6]}-{s[6:]}"


def _finalize_daily(df: pd.DataFrame) -> pd.DataFrame:
    """确保标准列、类型与排序；缺失的可选列置为 NaN。"""
    for col in STANDARD_COLS:
        if col not in df.columns:
            df[col] = pd.NA
    df = df[STANDARD_COLS].copy()
    df["date"] = pd.to_datetime(df["date"])
    for col in STANDARD_COLS[1:]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df.sort_values("date").reset_index(drop=True)


# ---------------------------------------------------------------- 交易日历 / 股票列表
def fetch_trade_calendar() -> pd.DataFrame:
    """交易日历（新浪），返回列 trade_date。"""
    df = _call(ak.tool_trade_date_hist_sina)
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    return df[["trade_date"]].drop_duplicates().sort_values("trade_date").reset_index(drop=True)


def fetch_stock_list() -> pd.DataFrame:
    """全 A 股列表（沪/深/北交易所官网聚合），返回列 code, name。"""
    df = _call(ak.stock_info_a_code_name)
    df = df.rename(columns={"code": "code", "name": "name"})
    df["code"] = df["code"].astype(str).str.zfill(6)
    df = df.drop_duplicates(subset="code").reset_index(drop=True)
    logger.info(f"股票列表获取成功: {len(df)} 只")
    return df[["code", "name"]]


# ---------------------------------------------------------------- 日线：三源实现
def _daily_sina(code: str, start_date: str, end_date: str) -> pd.DataFrame:
    """新浪日线。注意：turnover 为小数比例，pct_chg 需自行计算。"""
    df = _call(
        ak.stock_zh_a_daily,
        symbol=to_sina_symbol(code),
        start_date=start_date,
        end_date=end_date,
        adjust="",
    )
    df = df.rename(columns={"turnover": "turnover_ratio"})
    df["preclose"] = df["close"].shift(1)
    df["pct_chg"] = (df["close"] - df["preclose"]) / df["preclose"] * 100
    df["turnover"] = pd.to_numeric(df["turnover_ratio"], errors="coerce") * 100
    return _finalize_daily(df)


# ---- BaoStock 会话（单连接，非线程安全，用全局锁保护）----
_bs_lock = threading.Lock()
_bs_logged_in = False


def _bs_login() -> None:
    global _bs_logged_in
    if not _bs_logged_in:
        lg = bs.login()
        if lg.error_code != "0":
            raise RuntimeError(f"BaoStock 登录失败: {lg.error_msg}")
        _bs_logged_in = True
        atexit.register(_bs_logout)


def _bs_logout() -> None:
    global _bs_logged_in
    if _bs_logged_in:
        try:
            bs.logout()
        finally:
            _bs_logged_in = False


def _daily_baostock(code: str, start_date: str, end_date: str) -> pd.DataFrame:
    """BaoStock 日线（EOD，字段最全，含停牌/ST 标记）。"""
    fields = "date,open,high,low,close,preclose,volume,amount,turn,pctChg,tradestatus"
    with _bs_lock:
        _bs_login()
        rs = bs.query_history_k_data_plus(
            to_bs_code(code), fields,
            start_date=_yyyymmdd_to_date(start_date),
            end_date=_yyyymmdd_to_date(end_date),
            frequency="d", adjustflag="3",  # 3 = 不复权
        )
        if rs.error_code != "0":
            raise RuntimeError(f"BaoStock 查询失败[{code}]: {rs.error_msg}")
        rows = []
        while rs.next():
            rows.append(rs.get_row_data())
    if not rows:
        raise ValueError(f"BaoStock 无数据[{code}]")
    df = pd.DataFrame(rows, columns=rs.fields)
    df = df.rename(columns={"turn": "turnover", "pctChg": "pct_chg"})
    return _finalize_daily(df)


_EM_DAILY_MAP = {
    "日期": "date", "开盘": "open", "收盘": "close", "最高": "high", "最低": "low",
    "成交量": "volume", "成交额": "amount", "换手率": "turnover", "涨跌幅": "pct_chg",
}


def _daily_eastmoney(code: str, start_date: str, end_date: str) -> pd.DataFrame:
    """东方财富日线（兜底）。成交量单位为手，需 *100 转股。"""
    df = _call(
        ak.stock_zh_a_hist,
        symbol=code, period="daily",
        start_date=start_date, end_date=end_date, adjust="",
    )
    df = df.rename(columns=_EM_DAILY_MAP)
    if "close" not in df.columns:
        raise ValueError(f"东财日线字段异常[{code}]: {list(df.columns)}")
    df["volume"] = pd.to_numeric(df["volume"], errors="coerce") * 100
    return _finalize_daily(df)


DAILY_SOURCES = [
    ("sina", _daily_sina),
    ("baostock", _daily_baostock),
    ("eastmoney", _daily_eastmoney),
]


def fetch_stock_daily(code: str, start_date: str, end_date: str) -> tuple[pd.DataFrame, str]:
    """多源自动切换获取日线，返回 (标准 DataFrame, 成功的数据源名)。"""
    errors = []
    for name, func in DAILY_SOURCES:
        try:
            return func(code, start_date, end_date), name
        except Exception as e:  # noqa: BLE001 - 逐源降级
            errors.append(f"{name}:{type(e).__name__}:{str(e)[:60]}")
    raise RuntimeError(f"{code} 所有数据源均失败 -> " + " | ".join(errors))


# ---------------------------------------------------------------- 实时快照
_SNAPSHOT_MAP = {
    "代码": "code", "名称": "name", "最新价": "price", "涨跌幅": "pct_chg",
    "涨跌额": "change", "成交量": "volume", "成交额": "amount", "振幅": "amplitude",
    "最高": "high", "最低": "low", "今开": "open", "昨收": "prev_close",
    "量比": "volume_ratio", "换手率": "turnover", "市盈率-动态": "pe_ttm",
    "市净率": "pb", "总市值": "total_mv", "流通市值": "circ_mv",
    "60日涨跌幅": "pct_chg_60d", "年初至今涨跌幅": "pct_chg_ytd",
}


def _snapshot_eastmoney() -> pd.DataFrame:
    return _call(ak.stock_zh_a_spot_em)


def _snapshot_sina() -> pd.DataFrame:
    return _call(ak.stock_zh_a_spot)


def fetch_stock_snapshot() -> pd.DataFrame:
    """全市场实时快照（东财优先，新浪兜底）。"""
    errors = []
    for name, func in (("eastmoney", _snapshot_eastmoney), ("sina", _snapshot_sina)):
        try:
            df = func()
            break
        except Exception as e:  # noqa: BLE001
            errors.append(f"{name}:{type(e).__name__}:{str(e)[:60]}")
    else:
        raise RuntimeError("快照接口全部失败 -> " + " | ".join(errors))

    df = df.rename(columns={k: v for k, v in _SNAPSHOT_MAP.items() if k in df.columns})
    df["code"] = df["code"].astype(str).str.extract(r"(\d{6})", expand=False)
    df = df.drop(columns=[c for c in ("序号", "涨速", "5分钟涨跌") if c in df.columns])
    for col in df.columns:
        if col not in ("code", "name"):
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df["updated_at"] = pd.Timestamp.now()
    return df


if __name__ == "__main__":
    cal = fetch_trade_calendar()
    print("交易日历:", len(cal), "条, 最新:", cal["trade_date"].max().date())
    stocks = fetch_stock_list()
    print("股票列表:", len(stocks), "只, 示例:", stocks.head(3).to_dict("records"))
    daily, source = fetch_stock_daily("000001", "20260101", "20261231")
    print(f"日线[{source}]:", len(daily), "行")
    print(daily.tail(3).to_string())
    logger.info("数据源冒烟测试通过")
