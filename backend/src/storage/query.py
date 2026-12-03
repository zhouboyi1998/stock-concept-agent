"""DuckDB 查询服务：全市场截面聚合与个股日线读取。

- 全市场聚合走 DuckDB 对 stock_daily/*.parquet 做 glob 扫描，只取必要列；
- 结果带 TTL 内存缓存，避免每次请求重复扫描 ~686MB 数据；
- 各函数返回 dict，由 API 层用 pydantic（schemas.py）做契约校验；
- CLI（status / inspect）与 API 共用同一数据口径：文件数与行数用 pyarrow 元数据累加。

对外函数：
    market_overview()                市场概览（指标卡 / 涨跌家数 / 分布 / Top20 / 20日新高新低）
    stock_search(q, limit)           按代码或名称模糊搜索
    stock_daily(code, start, end)    个股日线（含 MA5/10/20/60 与信息卡）
    data_health()                    数据体检（全局统计 / 停更清单 / 失败清单 / 缺失值）
"""
from __future__ import annotations

import threading
import time

import duckdb
import pandas as pd

from src.config import CALENDAR_FILE, DATA_DIR, STOCK_DAILY_DIR, STOCK_LIST_FILE
from src.storage import store

# DuckDB 表函数路径统一用正斜杠（Windows 反斜杠在部分版本需转义）
_GLOB = (STOCK_DAILY_DIR / "*.parquet").as_posix()
_FAILED_FILE = DATA_DIR / "failed_codes.txt"

# 全市场列：DuckDB 只投影必要列，避免读入全部字段
# 注意：日线 parquet 不含 code 列（代码在文件名中），用 filename=true 从路径提取
_DAY_COLS = "open, high, low, close, preclose, volume, amount, turnover, pct_chg"
_CODE_EXPR = r"regexp_extract(filename, '([0-9]{6})\.parquet$', 1)"

# ---------------- TTL 缓存（线程安全，单进程内有效） ----------------

_CACHE: dict[str, tuple[float, object]] = {}
_CACHE_LOCK = threading.Lock()


def _cached(key: str, ttl: float, fn):
    """带 TTL 的进程内缓存：DuckDB 全市场扫描较重，接口层不必每次重算。"""
    now = time.time()
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit is not None and now - hit[0] < ttl:
            return hit[1]
    value = fn()
    with _CACHE_LOCK:
        _CACHE[key] = (time.time(), value)
    return value


def _f(x, nd: int = 2):
    """NaN/None 安全的浮点四舍五入，保证 JSON 里是 null 而不是 NaN。"""
    try:
        if x is None or pd.isna(x):
            return None
    except (TypeError, ValueError):
        return None
    return round(float(x), nd)


def _stock_names() -> dict[str, str]:
    """code -> name 映射（来自本地股票列表）。"""
    stocks = store.read_parquet(STOCK_LIST_FILE)
    if stocks is None or stocks.empty:
        return {}
    return dict(zip(stocks["code"].astype(str), stocks["name"].astype(str)))


# ---------------- 基础统计 ----------------


def _latest_bar_date() -> str:
    """全市场日线中最新的一根 K 线日期（YYYY-MM-DD）。"""

    def _compute() -> str:
        con = duckdb.connect()
        try:
            val = con.execute(f"SELECT max(date) FROM read_parquet('{_GLOB}')").fetchone()[0]
        finally:
            con.close()
        return pd.Timestamp(val).strftime("%Y-%m-%d")

    return _cached("latest_bar_date", 300, _compute)


def _dataset_stats() -> dict:
    """文件数 / 总行数 / 数据大小，口径与 CLI status 一致（pyarrow 元数据累加）。"""

    def _compute() -> dict:
        import pyarrow.parquet as pq

        files = sorted(STOCK_DAILY_DIR.glob("*.parquet"))
        total_rows = 0
        total_size = 0
        for f in files:
            try:
                total_rows += pq.ParquetFile(f).metadata.num_rows
                total_size += f.stat().st_size
            except Exception:  # noqa: BLE001 - 单个坏文件不影响整体统计
                continue
        return {"files": len(files), "total_rows": total_rows, "total_size_bytes": total_size}

    return _cached("dataset_stats", 600, _compute)


def _latest_day_df() -> pd.DataFrame:
    """最新交易日的全市场截面（~5500 行），供概览与体检复用。"""

    def _compute() -> pd.DataFrame:
        latest = _latest_bar_date()
        con = duckdb.connect()
        try:
            return con.execute(
                f"SELECT {_CODE_EXPR} AS code, {_DAY_COLS} "
                f"FROM read_parquet('{_GLOB}', filename=true) WHERE date = ?",
                [pd.Timestamp(latest)],
            ).df()
        finally:
            con.close()

    return _cached("latest_day_df", 300, _compute)


# ---------------- 市场概览 ----------------

_DIST_EDGES = [float("-inf"), -9, -7, -5, -3, -1, 0, 1, 3, 5, 7, 9, float("inf")]
_DIST_LABELS = ["≤-9", "-9~-7", "-7~-5", "-5~-3", "-3~-1", "-1~0", "0~1", "1~3", "3~5", "5~7", "7~9", ">9"]


def _new_high_low_20d() -> tuple[int, int]:
    """20 日新高 / 新低家数：以最近 20 根 K 线的收盘区间为基准（不含当日）。"""

    def _compute() -> tuple[int, int]:
        con = duckdb.connect()
        try:
            row = con.execute(
                f"""
                WITH base AS (
                    SELECT {_CODE_EXPR} AS code, date, close
                    FROM read_parquet('{_GLOB}', filename=true)
                ),
                ranked AS (
                    SELECT code, close,
                           ROW_NUMBER() OVER (PARTITION BY code ORDER BY date DESC) AS rn,
                           MAX(close) OVER (
                               PARTITION BY code ORDER BY date DESC
                               ROWS BETWEEN 1 FOLLOWING AND 20 FOLLOWING
                           ) AS prev_max20,
                           MIN(close) OVER (
                               PARTITION BY code ORDER BY date DESC
                               ROWS BETWEEN 1 FOLLOWING AND 20 FOLLOWING
                           ) AS prev_min20
                    FROM base
                )
                SELECT
                    COUNT(*) FILTER (WHERE close >= prev_max20) AS new_highs,
                    COUNT(*) FILTER (WHERE close <= prev_min20) AS new_lows
                FROM ranked
                WHERE rn = 1 AND prev_max20 IS NOT NULL
                """
            ).fetchone()
        finally:
            con.close()
        return int(row[0] or 0), int(row[1] or 0)

    return _cached("new_high_low_20d", 300, _compute)


def _rank_top(df: pd.DataFrame, names: dict[str, str], col: str, n: int = 20) -> list[dict]:
    """按指定列取前 n 名，附股票名称。"""
    tmp = df.dropna(subset=[col]).nlargest(n, col)
    return [
        {
            "code": str(r.code),
            "name": names.get(str(r.code), "未知"),
            "close": _f(r.close),
            "pct_chg": _f(r.pct_chg),
            "amount": _f(r.amount, 0),
            "turnover": _f(r.turnover),
        }
        for r in tmp.itertuples()
    ]


def market_overview() -> dict:
    """市场概览聚合：三页对齐 CLI 口径（最新交易日 / 股票数 / 总行数 / 大小）。"""
    stats = _dataset_stats()
    names = _stock_names()
    df = _latest_day_df()
    new_highs, new_lows = _new_high_low_20d()

    pct = df["pct_chg"].dropna()
    breadth = {
        "up": int((pct > 0).sum()),
        "down": int((pct < 0).sum()),
        "flat": int((pct == 0).sum()),
        # 粗口径：主板 ±10% 规则下 ≥9.8% 近似涨停（创业板/科创板 20% 会有低估，V0 仅作参考）
        "limit_up": int((pct >= 9.8).sum()),
        "limit_down": int((pct <= -9.8).sum()),
    }

    bins = pd.cut(pct, bins=_DIST_EDGES, labels=_DIST_LABELS, right=False)
    counts = bins.value_counts().reindex(_DIST_LABELS, fill_value=0)
    distribution = [{"label": label, "count": int(counts[label])} for label in _DIST_LABELS]

    return {
        "cards": {
            "latest_date": _latest_bar_date(),
            "stock_count": len(names),
            "total_rows": stats["total_rows"],
            "data_size_bytes": stats["total_size_bytes"],
        },
        "breadth": breadth,
        "distribution": distribution,
        "top_amount": _rank_top(df, names, "amount"),
        "top_turnover": _rank_top(df, names, "turnover"),
        "new_highs": new_highs,
        "new_lows": new_lows,
    }


# ---------------- 个股搜索与日线 ----------------


def stock_search(q: str, limit: int = 20) -> list[dict]:
    """按代码或名称模糊搜索；q 为空时返回前 limit 只（按代码排序）。"""
    stocks = store.read_parquet(STOCK_LIST_FILE)
    if stocks is None or stocks.empty:
        return []
    stocks = stocks.copy()
    stocks["code"] = stocks["code"].astype(str)
    q = (q or "").strip()
    if q:
        mask = stocks["code"].str.contains(q, regex=False) | stocks["name"].astype(str).str.contains(q, regex=False)
        stocks = stocks[mask]
    stocks = stocks.sort_values("code").head(max(1, min(limit, 100)))
    return [{"code": r.code, "name": str(r.name)} for r in stocks.itertuples()]


def _parse_date(value: str, label: str) -> pd.Timestamp:
    try:
        return pd.Timestamp(value)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"{label} 日期格式无效: {value}（应为 YYYY-MM-DD）") from exc


def stock_daily(code: str, start: str | None = None, end: str | None = None) -> dict | None:
    """个股日线（不复权）：默认返回最近 250 个交易日；MA 在全历史上计算后裁剪。

    本地无该股数据返回 None；区间无数据抛 ValueError。
    """
    df = store.load_stock_daily(code)
    if df is None or df.empty:
        return None

    df = df.sort_values("date").reset_index(drop=True)
    for n in (5, 10, 20, 60):
        df[f"ma{n}"] = df["close"].rolling(n).mean()

    if start is not None:
        df = df[df["date"] >= _parse_date(start, "start")]
    if end is not None:
        df = df[df["date"] <= _parse_date(end, "end")]
    if start is None and end is None:
        df = df.tail(250)
    if df.empty:
        raise ValueError("所选区间内无数据")

    view = df.reset_index(drop=True)
    first, last = view.iloc[0], view.iloc[-1]
    range_pct = (last["close"] / first["close"] - 1) * 100 if first["close"] else None
    vol_annual = view["pct_chg"].std() * (250 ** 0.5)

    info = {
        "code": code,
        "name": _stock_names().get(code, "未知"),
        "latest_date": pd.Timestamp(last["date"]).strftime("%Y-%m-%d"),
        "close": _f(last["close"]),
        "pct_chg": _f(last["pct_chg"]),
        "turnover": _f(last["turnover"]),
        "range_pct_chg": _f(range_pct),
        "volatility_annual": _f(vol_annual),
        "range_high": _f(view["high"].max()),
        "range_low": _f(view["low"].min()),
        "rows": int(len(view)),
    }

    bars = [
        {
            "date": pd.Timestamp(r.date).strftime("%Y-%m-%d"),
            "open": _f(r.open),
            "high": _f(r.high),
            "low": _f(r.low),
            "close": _f(r.close),
            "volume": _f(r.volume, 0),
            "amount": _f(r.amount, 0),
            "turnover": _f(r.turnover),
            "pct_chg": _f(r.pct_chg),
            "ma5": _f(r.ma5, 3),
            "ma10": _f(r.ma10, 3),
            "ma20": _f(r.ma20, 3),
            "ma60": _f(r.ma60, 3),
        }
        for r in view.itertuples()
    ]
    return {"info": info, "bars": bars}


# ---------------- 数据体检 ----------------


def _per_code_last_dates() -> pd.DataFrame:
    """每只股票本地数据的最后日期（code, last_date）。"""

    def _compute() -> pd.DataFrame:
        con = duckdb.connect()
        try:
            return con.execute(
                f"""
                SELECT code, max(d) AS last_date
                FROM (
                    SELECT {_CODE_EXPR} AS code, date AS d
                    FROM read_parquet('{_GLOB}', filename=true)
                )
                GROUP BY code
                """
            ).df()
        finally:
            con.close()

    return _cached("per_code_last_dates", 300, _compute)


def _failed_codes() -> list[str]:
    """读取 failed_codes.txt 中的失败代码（每行 code<TAB>原因）。"""
    if not _FAILED_FILE.exists():
        return []
    codes = []
    for line in _FAILED_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            codes.append(line.split("\t")[0])
    return codes


def data_health() -> dict:
    """数据体检：全局统计 + 停更股票清单 + 失败清单 + 最新日缺失值。"""
    stats = _dataset_stats()
    latest = _latest_bar_date()
    names = _stock_names()

    stocks = store.read_parquet(STOCK_LIST_FILE)
    stock_count = 0 if stocks is None else int(len(stocks))
    stock_updated = None
    if stocks is not None and "updated_at" in stocks.columns and not stocks.empty:
        stock_updated = pd.Timestamp(stocks["updated_at"].max()).strftime("%Y-%m-%d %H:%M:%S")

    cal = store.read_parquet(CALENDAR_FILE)
    calendar_count = 0 if cal is None else int(len(cal))
    calendar_latest = None
    if cal is not None and not cal.empty:
        # 注意：日历含未来日期（预排到年底），这里仅表示「日历覆盖至」，不是最新交易日
        calendar_latest = pd.Timestamp(cal["trade_date"].max()).strftime("%Y-%m-%d")

    # 停更清单：最后交易日落后于全市场最新交易日
    last_df = _per_code_last_dates().copy()
    last_df["last_date"] = pd.to_datetime(last_df["last_date"])
    last_df["lag_days"] = (pd.Timestamp(latest) - last_df["last_date"]).dt.days
    stale = last_df[last_df["lag_days"] > 0].sort_values("lag_days", ascending=False)
    stale_stocks = [
        {
            "code": str(r.code),
            "name": names.get(str(r.code), "未知"),
            "last_date": pd.Timestamp(r.last_date).strftime("%Y-%m-%d"),
            "lag_days": int(r.lag_days),
        }
        for r in stale.head(200).itertuples()
    ]

    # 最新交易日缺失值（当日截面）
    day_df = _latest_day_df()
    missing_stats = {
        col: int(day_df[col].isna().sum())
        for col in ["open", "high", "low", "close", "preclose", "volume", "amount", "turnover", "pct_chg"]
        if col in day_df.columns
    }

    return {
        "files": stats["files"],
        "total_rows": stats["total_rows"],
        "data_size_bytes": stats["total_size_bytes"],
        "latest_bar_date": latest,
        "stock_list_count": stock_count,
        "stock_list_updated_at": stock_updated,
        "calendar_count": calendar_count,
        "calendar_latest": calendar_latest,
        "stale_count": int(len(stale)),
        "stale_stocks": stale_stocks,
        "failed_codes": _failed_codes(),
        "missing_stats": missing_stats,
    }
