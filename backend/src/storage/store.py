"""Parquet 存储层：原子写入、增量合并、最后日期查询。"""
from __future__ import annotations

import os

import pandas as pd
from loguru import logger

from src.config import STOCK_DAILY_DIR


def read_parquet(path) -> pd.DataFrame | None:
    """读取 parquet，文件不存在返回 None。"""
    if not os.path.exists(path):
        return None
    return pd.read_parquet(path)


def write_parquet(df: pd.DataFrame, path) -> None:
    """原子写入：先写临时文件再替换，避免中途失败损坏数据。"""
    tmp = str(path) + ".tmp"
    df.to_parquet(tmp, index=False)
    os.replace(tmp, path)


def stock_daily_path(code: str):
    return STOCK_DAILY_DIR / f"{code}.parquet"


def load_stock_daily(code: str) -> pd.DataFrame | None:
    return read_parquet(stock_daily_path(code))


def save_stock_daily(code: str, df: pd.DataFrame) -> None:
    write_parquet(df, stock_daily_path(code))


def merge_incremental(old: pd.DataFrame | None, new: pd.DataFrame, key: str = "date") -> pd.DataFrame:
    """增量合并：新数据覆盖旧数据同日记录，按日期排序去重。"""
    if old is None or old.empty:
        return new.drop_duplicates(subset=key, keep="last").sort_values(key).reset_index(drop=True)
    merged = pd.concat([old, new], ignore_index=True)
    merged = merged.drop_duplicates(subset=key, keep="last")
    return merged.sort_values(key).reset_index(drop=True)


def last_date(code: str) -> pd.Timestamp | None:
    """本地已有数据的最后日期，无数据返回 None。"""
    df = load_stock_daily(code)
    if df is None or df.empty:
        return None
    return pd.Timestamp(df["date"].max())
