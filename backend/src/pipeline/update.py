"""数据更新管道：交易日历 -> 股票列表 -> 日线（全量初始化 / 增量更新）。"""
from __future__ import annotations

import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

import pandas as pd
from loguru import logger

from src.config import (
    CALENDAR_FILE,
    DATA_DIR,
    HISTORY_START,
    MAX_WORKERS,
    SNAPSHOT_FILE,
    STOCK_DAILY_DIR,
    STOCK_LIST_FILE,
)
from src.datasource import ak_client
from src.storage import store


def _fmt(d: pd.Timestamp | date) -> str:
    return pd.Timestamp(d).strftime("%Y%m%d")


def update_calendar() -> pd.DataFrame:
    """刷新交易日历并落盘。"""
    cal = ak_client.fetch_trade_calendar()
    store.write_parquet(cal, CALENDAR_FILE)
    logger.info(f"交易日历已更新: {len(cal)} 条, 最新交易日 {cal['trade_date'].max().date()}")
    return cal


def latest_trade_date() -> pd.Timestamp:
    """本地日历中 <= 今天的最后一个交易日。"""
    cal = store.read_parquet(CALENDAR_FILE)
    if cal is None:
        cal = update_calendar()
    today = pd.Timestamp(date.today())
    valid = cal[cal["trade_date"] <= today]
    if valid.empty:
        raise ValueError("交易日历中没有早于今天的交易日，请检查日历数据")
    return pd.Timestamp(valid["trade_date"].max())


def update_stock_list() -> pd.DataFrame:
    """刷新全 A 股票列表并落盘。"""
    stocks = ak_client.fetch_stock_list()
    stocks["updated_at"] = pd.Timestamp.now()
    store.write_parquet(stocks, STOCK_LIST_FILE)
    logger.info(f"股票列表已更新: {len(stocks)} 只")
    return stocks


def update_snapshot() -> pd.DataFrame:
    """刷新全市场实时快照并落盘。"""
    snap = ak_client.fetch_stock_snapshot()
    store.write_parquet(snap, SNAPSHOT_FILE)
    logger.info(f"全市场快照已更新: {len(snap)} 只股票")
    return snap


def _load_codes(limit: int | None = None) -> list[str]:
    """从本地股票列表读取待更新代码。"""
    stocks = store.read_parquet(STOCK_LIST_FILE)
    if stocks is None:
        stocks = update_stock_list()
    codes = stocks["code"].astype(str).tolist()
    return codes[:limit] if limit else codes


def _update_one(code: str, end_date: str, init: bool) -> tuple[str, str, int, str | None]:
    """更新单只股票日线，返回 (code, 状态, 新增行数, 数据源)。"""
    end_ts = pd.Timestamp(date(int(end_date[:4]), int(end_date[4:6]), int(end_date[6:])))
    existing = store.load_stock_daily(code)

    if init or existing is None or existing.empty:
        start_date = HISTORY_START
    else:
        last = pd.Timestamp(existing["date"].max())
        if last >= end_ts:
            return code, "ok", 0, None  # 已是最新，跳过请求
        # 回看 7 天缓冲：保证 preclose / pct_chg 等衍生字段连续
        start_date = _fmt(last - pd.Timedelta(days=7))

    try:
        new, source = ak_client.fetch_stock_daily(code, start_date, end_date)
    except Exception as e:  # noqa: BLE001 - 单只失败不影响整体
        return code, f"error:{type(e).__name__}:{str(e)[:100]}", 0, None

    old_rows = 0 if existing is None else len(existing)
    merged = store.merge_incremental(existing, new)
    store.save_stock_daily(code, merged)
    return code, "ok", len(merged) - old_rows, source


def update_daily_bars(
    codes: list[str] | None = None,
    init: bool = False,
    limit: int | None = None,
    workers: int = MAX_WORKERS,
) -> dict:
    """批量更新日线。

    - init=True  : 从 HISTORY_START 起全量拉取（已存在的数据会合并覆盖）
    - init=False : 从本地最后日期增量拉取；本地无数据则自动从 HISTORY_START 补全
    - codes=None : 使用股票列表中的全部股票
    """
    if codes is None:
        codes = _load_codes(limit)
    elif limit:
        codes = codes[:limit]

    end_date = _fmt(latest_trade_date())
    total = len(codes)
    logger.info(f"开始{'全量初始化' if init else '增量更新'}日线: {total} 只股票, 截至 {end_date}, 并发 {workers}")

    stats = {"ok": 0, "empty": 0, "failed": [], "rows_added": 0, "sources": Counter()}
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_update_one, c, end_date, init): c for c in codes}
        for i, fut in enumerate(as_completed(futures), 1):
            code, status, added, source = fut.result()
            if status == "ok":
                stats["ok"] += 1
                stats["rows_added"] += added
                if source:
                    stats["sources"][source] += 1
            elif status == "empty":
                stats["empty"] += 1
            else:
                stats["failed"].append((code, status))
                logger.warning(f"{code} 更新失败: {status}")
            if i % 100 == 0 or i == total:
                elapsed = time.time() - t0
                speed = i / elapsed if elapsed > 0 else 0
                logger.info(
                    f"进度 {i}/{total} ({i/total:.1%}), 速度 {speed:.1f} 只/秒, "
                    f"新增 {stats['rows_added']} 行, 失败 {len(stats['failed'])}"
                )

    elapsed = time.time() - t0
    logger.info(
        f"日线更新完成: 成功 {stats['ok']}, 空数据 {stats['empty']}, 失败 {len(stats['failed'])}, "
        f"新增 {stats['rows_added']} 行, 耗时 {elapsed:.0f}s, 数据源分布 {dict(stats['sources'])}"
    )
    if stats["failed"]:
        fail_file = STOCK_DAILY_DIR.parent / "failed_codes.txt"
        fail_file.write_text("\n".join(f"{c}\t{s}" for c, s in stats["failed"]), encoding="utf-8")
        logger.info(f"失败清单已写入 {fail_file}")
    return stats


def show_status() -> None:
    """打印本地数据概况。"""
    import pyarrow.parquet as pq

    files = sorted(STOCK_DAILY_DIR.glob("*.parquet"))
    total_rows = 0
    for f in files:
        try:
            total_rows += pq.ParquetFile(f).metadata.num_rows
        except Exception:  # noqa: BLE001
            continue
    print(f"日线文件数 : {len(files)}")
    print(f"日线总行数 : {total_rows:,}")
    stocks = store.read_parquet(STOCK_LIST_FILE)
    if stocks is not None:
        print(f"股票列表   : {len(stocks)} 只  更新时间: {stocks['updated_at'].max()}")
    snap = store.read_parquet(SNAPSHOT_FILE)
    if snap is not None:
        print(f"实时快照   : {len(snap)} 只  更新时间: {snap['updated_at'].max()}")
    cal = store.read_parquet(CALENDAR_FILE)
    if cal is not None:
        print(f"交易日历   : {len(cal)} 条, 最新交易日 {cal['trade_date'].max().date()}")


def _stock_name(code: str) -> str:
    """从本地股票列表查名称。"""
    stocks = store.read_parquet(STOCK_LIST_FILE)
    if stocks is not None and "name" in stocks.columns:
        hit = stocks.loc[stocks["code"].astype(str) == code, "name"]
        if not hit.empty:
            return str(hit.iloc[0])
    return "未知"


SHOW_COLS = ["date", "open", "high", "low", "close", "volume", "amount", "turnover", "pct_chg"]


def show_stock(code: str, rows: int = 10, export: bool = False) -> None:
    """打印单只股票的本地日线数据，可选导出 CSV（Excel 可直接打开）。"""
    path = STOCK_DAILY_DIR / f"{code}.parquet"
    df = store.load_stock_daily(code)
    if df is None or df.empty:
        print(f"[{code}] 本地无数据，请先运行: python main.py update --mode init --limit 1")
        return

    print(f"股票代码 : {code}  {_stock_name(code)}")
    print(f"数据文件 : {path}  ({path.stat().st_size / 1024:.0f} KB)")
    print(f"行数     : {len(df):,}")
    print(f"日期范围 : {df['date'].min().date()} -> {df['date'].max().date()}")
    na = df.isna().sum()
    na = {k: int(v) for k, v in na[na > 0].items()}
    print(f"缺失值   : {na or '无'}")

    print(f"\n最近 {rows} 行:")
    tail = df[SHOW_COLS].tail(rows).copy()
    tail["date"] = tail["date"].dt.strftime("%Y-%m-%d")
    print(tail.to_string(index=False))

    print("\n全历史数值统计:")
    print(df[["open", "high", "low", "close", "turnover", "pct_chg"]].describe().round(2).to_string())

    if export:
        out_dir = DATA_DIR / "exports"
        out_dir.mkdir(parents=True, exist_ok=True)
        out = out_dir / f"{code}.csv"
        df[SHOW_COLS].to_csv(out, index=False, encoding="utf-8-sig")
        print(f"\n已导出 CSV: {out}（utf-8-sig 编码，Excel 双击即可打开）")
