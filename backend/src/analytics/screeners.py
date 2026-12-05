"""选股筛选器（S1-B）：条件 DSL v0。

DSL 约定（与 PLAN 5.1 一致）：
    {"conditions": [{"field": "close", "op": ">", "ref": "ma20"},
                    {"field": "rsi14", "op": "<", "value": 70}],
     "order_by": [{"field": "pct_chg", "desc": true}],
     "limit": 50}

- 条件之间 AND；字段来自 RAW_FIELDS（原始行情列）与 INDICATORS（技术指标）；
- 每个条件右侧二选一：value（常数）或 ref（另一字段）；
- op 支持 > >= < <= between（between 的 value 为 [下限, 上限]）。

执行策略（两级过滤，控制全市场筛选耗时）：
    1. DuckDB 读最新交易日全市场截面（~5500 行，进程内按日期复用）；
    2. 先应用"纯原始字段"条件缩小宇宙；
    3. 对剩余股票并行加载最近 120 根 K 线，**只计算 DSL 引用到的指标**；
    4. 应用指标条件 → 排序 → limit；
    5. 结果缓存 60s（筛选属重计算，重复请求秒回）。

口径：不复权日线；跳过指标数据不足（预热期）的股票，计入 skipped。
"""
from __future__ import annotations

import json
import operator
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import duckdb
import pandas as pd

from src.analytics import indicators
from src.config import STOCK_DAILY_DIR
from src.storage import query as market_query
from src.storage import store

# ---------------- 字段注册表 ----------------

# 原始行情列：可在 DuckDB 截面上直接过滤（无需计算指标）
RAW_FIELDS: dict[str, tuple[str, str]] = {
    "close": ("收盘价", "元"),
    "open": ("开盘价", "元"),
    "high": ("最高价", "元"),
    "low": ("最低价", "元"),
    "preclose": ("昨收价", "元"),
    "volume": ("成交量", "股"),
    "amount": ("成交额", "元"),
    "turnover": ("换手率", "%"),
    "pct_chg": ("涨跌幅", "%"),
}

# 指标单位（展示用；ret/volatility 为小数，0.05 = 5%）
_INDICATOR_UNITS: dict[str, str] = {
    "ma5": "元", "ma10": "元", "ma20": "元", "ma60": "元",
    "ema12": "元", "ema26": "元",
    "dif": "元", "dea": "元", "macd_hist": "元",
    "rsi6": "", "rsi14": "",
    "vol_ma5": "股", "vol_ma10": "股", "volume_ratio": "倍",
    "ret5": "小数", "ret20": "小数", "ret60": "小数",
    "volatility20": "小数", "volatility60": "小数",
}

OPS: dict[str, str] = {">": "大于", ">=": "大于等于", "<": "小于", "<=": "小于等于", "between": "介于"}
_COMPARE = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le}

_ALL_FIELDS: set[str] = set(RAW_FIELDS) | set(indicators.INDICATORS)
_FIXED_ITEM_COLS: set[str] = {"close", "pct_chg", "turnover", "amount"}  # items 固定输出的基础列

DEFAULT_LIMIT = 50
MAX_LIMIT = 200
_WARMUP_ROWS = 120   # 指标预热所需的尾部 K 线数（最长窗口 60 日 + 余量）
_MAX_WORKERS = 8     # 指标计算线程数（读盘 IO + numpy 计算，可超过采集限频的 4）
_RESULT_TTL = 60.0

# ---------------- 进程内缓存 ----------------

_SNAPSHOT: dict[str, pd.DataFrame] = {}          # latest_date -> 全市场截面
_SNAPSHOT_LOCK = threading.Lock()

_RESULT_CACHE: dict[str, tuple[float, dict]] = {}
_RESULT_LOCK = threading.Lock()


def _f(x, nd: int = 2):
    """NaN/None 安全的浮点四舍五入（JSON 输出 null 而非 NaN）。"""
    try:
        if x is None or pd.isna(x):
            return None
    except (TypeError, ValueError):
        return None
    return round(float(x), nd)


# ---------------- 字段目录（GET /api/screener/fields） ----------------


def field_catalog() -> dict:
    """可用字段 / 操作符 / 限制 / 最新交易日，供前端动态渲染筛选表单。"""
    fields = [
        {"name": name, "cn": cn, "kind": "raw", "unit": unit}
        for name, (cn, unit) in RAW_FIELDS.items()
    ]
    fields += [
        {"name": name, "cn": spec.cn, "kind": "indicator", "unit": _INDICATOR_UNITS[name]}
        for name, spec in indicators.INDICATORS.items()
    ]
    return {
        "fields": fields,
        "ops": [{"op": op, "cn": cn} for op, cn in OPS.items()],
        "default_limit": DEFAULT_LIMIT,
        "max_limit": MAX_LIMIT,
        "latest_date": market_query._latest_bar_date(),
        "note": "不复权口径；条件之间为 AND；ret/volatility 为小数（0.05 = 5%）",
    }


# ---------------- DSL 校验与条件应用 ----------------


def _validate(conditions: list[dict], order_by: list[dict] | None, limit: int) -> None:
    """防御性校验（正常请求已被 pydantic 契约层拦截）。"""
    if not conditions:
        raise ValueError("conditions 不能为空")
    if not (1 <= limit <= MAX_LIMIT):
        raise ValueError(f"limit 须在 1~{MAX_LIMIT} 之间")
    for c in conditions:
        field, op = c.get("field"), c.get("op")
        if field not in _ALL_FIELDS:
            raise ValueError(f"未知字段: {field}")
        if op not in OPS:
            raise ValueError(f"未知操作符: {op}")
        has_value = c.get("value") is not None
        has_ref = bool(c.get("ref"))
        if has_value == has_ref:
            raise ValueError(f"条件 {field} 须在 value 与 ref 中二选一")
        if has_ref and c["ref"] not in _ALL_FIELDS:
            raise ValueError(f"未知引用字段: {c['ref']}")
        if op == "between":
            if not has_value or not isinstance(c["value"], list) or len(c["value"]) != 2:
                raise ValueError("between 需要 value 为 [下限, 上限]")
            if c["value"][0] > c["value"][1]:
                raise ValueError("between 下限不能大于上限")
    for o in order_by or []:
        if o.get("field") not in _ALL_FIELDS:
            raise ValueError(f"未知排序字段: {o.get('field')}")


def _apply(df: pd.DataFrame, cond: dict) -> pd.DataFrame:
    """对截面 DataFrame 应用单个条件，NaN 视为不命中。"""
    field, op = cond["field"], cond["op"]
    if op == "between":
        lo, hi = cond["value"]
        mask = df[field].between(lo, hi, inclusive="both")
    else:
        right = df[cond["ref"]] if cond.get("ref") else cond["value"]
        mask = _COMPARE[op](df[field], right)
    return df[mask.fillna(False)]


# ---------------- 全市场截面与指标计算 ----------------


def _snapshot(latest: str) -> pd.DataFrame:
    """最新交易日全市场截面（code + RAW_FIELDS 列），按日期进程内复用。"""
    with _SNAPSHOT_LOCK:
        cached = _SNAPSHOT.get(latest)
        if cached is not None:
            return cached

    glob = (STOCK_DAILY_DIR / "*.parquet").as_posix()
    cols = ", ".join(RAW_FIELDS)
    con = duckdb.connect()
    try:
        df = con.execute(
            f"SELECT regexp_extract(filename, '([0-9]{{6}})\\.parquet$', 1) AS code, {cols} "
            f"FROM read_parquet('{glob}', filename=true) WHERE date = ?",
            [pd.Timestamp(latest)],
        ).df()
    finally:
        con.close()

    with _SNAPSHOT_LOCK:
        _SNAPSHOT.clear()
        _SNAPSHOT[latest] = df
    return df


def _calc_one(code: str, fields: list[str]) -> tuple[str, dict] | None:
    """单股票指标计算：只取尾部预热窗口；失败/无数据返回 None。"""
    try:
        daily = store.load_stock_daily(code)
        if daily is None or daily.empty:
            return None
        return code, indicators.latest_values(daily.tail(_WARMUP_ROWS), fields)
    except Exception:  # noqa: BLE001 - 单只股票失败不影响整体筛选
        return None


def _calc_many(codes: list[str], fields: list[str]) -> pd.DataFrame:
    """并行计算指定股票的指标，返回 code + 指标列（失败股票被丢弃）。"""
    with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as pool:
        results = [r for r in pool.map(lambda c: _calc_one(c, fields), codes) if r is not None]
    return pd.DataFrame([{"code": code, **vals} for code, vals in results])


# ---------------- 主入口：执行筛选 ----------------


def screen(conditions: list[dict], order_by: list[dict] | None = None, limit: int = DEFAULT_LIMIT) -> dict:
    """执行筛选 DSL，返回命中列表与执行统计（含两级过滤各阶段计数）。"""
    _validate(conditions, order_by, limit)

    key = json.dumps({"c": conditions, "o": order_by, "l": limit}, ensure_ascii=False, sort_keys=True)
    now = time.time()
    with _RESULT_LOCK:
        hit = _RESULT_CACHE.get(key)
        if hit and now - hit[0] < _RESULT_TTL:
            return {**hit[1], "cached": True, "elapsed_ms": 0}

    t0 = time.perf_counter()
    latest = market_query._latest_bar_date()
    df = _snapshot(latest)
    universe = len(df)

    # 拆分条件：不涉及指标的可提前在截面上过滤
    early, late = [], []
    for c in conditions:
        uses_indicator = c["field"] in indicators.INDICATORS or c.get("ref") in indicators.INDICATORS
        (late if uses_indicator else early).append(c)
    for c in early:
        df = _apply(df, c)
    after_raw = len(df)

    # 条件与排序涉及的指标字段（只算这些，避免全量 19 列计算）
    need: set[str] = set()
    for c in conditions:
        for name in (c["field"], c.get("ref")):
            if name in indicators.INDICATORS:
                need.add(name)
    for o in order_by or []:
        if o["field"] in indicators.INDICATORS:
            need.add(o["field"])

    skipped = 0
    if need and not df.empty:
        ind_df = _calc_many(df["code"].tolist(), sorted(need))
        skipped = len(df) - len(ind_df)
        df = df.merge(ind_df, on="code", how="inner")

    for c in late:
        df = _apply(df, c)
    total = len(df)

    # 排序：默认按涨跌幅降序
    if order_by:
        df = df.sort_values(
            by=[o["field"] for o in order_by],
            ascending=[not o.get("desc", True) for o in order_by],
            na_position="last",
        )
    else:
        df = df.sort_values("pct_chg", ascending=False, na_position="last")

    # items 中额外展示的字段：条件与排序涉及、且不在固定基础列中的字段
    show_fields: list[str] = []
    for c in conditions:
        for name in (c["field"], c.get("ref")):
            if name and name not in _FIXED_ITEM_COLS and name not in show_fields:
                show_fields.append(name)
    for o in order_by or []:
        if o["field"] not in _FIXED_ITEM_COLS and o["field"] not in show_fields:
            show_fields.append(o["field"])

    names = market_query._stock_names()
    items = []
    for row in df.head(limit).itertuples(index=False):
        d = row._asdict()
        items.append(
            {
                "code": str(d["code"]),
                "name": names.get(str(d["code"]), "未知"),
                "close": _f(d.get("close")),
                "pct_chg": _f(d.get("pct_chg")),
                "turnover": _f(d.get("turnover")),
                "amount": _f(d.get("amount")),
                "values": {name: _f(d.get(name)) for name in show_fields},
            }
        )

    result = {
        "latest_date": latest,
        "universe": universe,
        "after_raw_filter": after_raw,
        "skipped": skipped,
        "total": total,
        "elapsed_ms": int((time.perf_counter() - t0) * 1000),
        "cached": False,
        "items": items,
        "conditions": conditions,
    }
    with _RESULT_LOCK:
        _RESULT_CACHE[key] = (time.time(), {k: v for k, v in result.items() if k != "elapsed_ms"})
    return result
