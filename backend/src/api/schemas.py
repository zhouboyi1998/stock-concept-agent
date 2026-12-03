"""API 响应模型（契约层）。

与 frontend/src/api/types.ts 保持一一对应；路由层只做参数校验与序列化，
业务逻辑全部在 src/storage/query.py 等服务中完成。
"""
from __future__ import annotations

from pydantic import BaseModel

# ---------------- 通用 ----------------


class HealthOut(BaseModel):
    status: str
    server_time: str


# ---------------- 市场概览 ----------------


class MetricCards(BaseModel):
    latest_date: str          # 最新交易日 YYYY-MM-DD
    stock_count: int          # 股票列表数量
    total_rows: int           # 日线总行数（与 CLI status 一致）
    data_size_bytes: int      # 数据文件总大小（字节）


class BreadthOut(BaseModel):
    up: int
    down: int
    flat: int
    limit_up: int             # 粗口径：涨跌幅 ≥ +9.8%
    limit_down: int           # 粗口径：涨跌幅 ≤ -9.8%


class DistributionItem(BaseModel):
    label: str                # 涨跌幅区间标签，如 "-1~0"
    count: int


class RankItem(BaseModel):
    code: str
    name: str
    close: float | None
    pct_chg: float | None
    amount: float | None      # 成交额（元）
    turnover: float | None    # 换手率（%）


class MarketOverviewOut(BaseModel):
    cards: MetricCards
    breadth: BreadthOut
    distribution: list[DistributionItem]
    top_amount: list[RankItem]
    top_turnover: list[RankItem]
    new_highs: int            # 20 日新高家数
    new_lows: int             # 20 日新低家数


# ---------------- 个股 ----------------


class StockHit(BaseModel):
    code: str
    name: str


class SearchOut(BaseModel):
    items: list[StockHit]


class BarOut(BaseModel):
    date: str
    open: float | None
    high: float | None
    low: float | None
    close: float | None
    volume: float | None      # 成交量（股）
    amount: float | None      # 成交额（元）
    turnover: float | None    # 换手率（%）
    pct_chg: float | None     # 涨跌幅（%）
    ma5: float | None
    ma10: float | None
    ma20: float | None
    ma60: float | None


class StockInfoOut(BaseModel):
    code: str
    name: str
    latest_date: str          # 区间内最后一根 K 线日期
    close: float | None
    pct_chg: float | None
    turnover: float | None
    range_pct_chg: float | None      # 区间涨跌幅（%）
    volatility_annual: float | None  # 年化波动率（%，按日收益 std × √250）
    range_high: float | None
    range_low: float | None
    rows: int


class StockDailyOut(BaseModel):
    """注意：价格口径为不复权（本地库存储原始价），前端需标注。"""
    info: StockInfoOut
    bars: list[BarOut]


# ---------------- 数据体检 ----------------


class StaleStock(BaseModel):
    code: str
    name: str
    last_date: str
    lag_days: int


class DataHealthOut(BaseModel):
    files: int
    total_rows: int
    data_size_bytes: int
    latest_bar_date: str
    stock_list_count: int
    stock_list_updated_at: str | None
    calendar_count: int
    calendar_latest: str | None      # 日历覆盖至（含未来日期，仅供展示）
    stale_count: int
    stale_stocks: list[StaleStock]   # 最多返回 200 条
    failed_codes: list[str]
    missing_stats: dict[str, int]    # 最新交易日各字段缺失数
