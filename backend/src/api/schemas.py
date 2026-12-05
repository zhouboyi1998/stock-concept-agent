"""API 响应模型（契约层）。

与 frontend/src/api/types.ts 保持一一对应；路由层只做参数校验与序列化，
业务逻辑全部在 src/storage/query.py 等服务中完成。
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from src.agent.contracts import ToolTrace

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


# ---------------- 选股筛选（S1） ----------------


class ConditionIn(BaseModel):
    """单个筛选条件：field op (value | ref)，条件之间为 AND。"""

    field: str                                            # 字段名，见 GET /api/screener/fields
    op: Literal[">", ">=", "<", "<=", "between"]
    value: float | list[float] | None = None              # 常数比较值；between 为 [下限, 上限]
    ref: str | None = None                                # 与另一字段比较（与 value 二选一）


class OrderByIn(BaseModel):
    field: str
    desc: bool = True


class ScreenIn(BaseModel):
    conditions: list[ConditionIn] = Field(min_length=1)
    order_by: list[OrderByIn] | None = None
    limit: int = Field(50, ge=1, le=200)


class ScreenItem(BaseModel):
    code: str
    name: str
    close: float | None
    pct_chg: float | None
    turnover: float | None
    amount: float | None
    values: dict[str, float | None]   # 条件/排序涉及的其余字段值（含指标）


class ScreenOut(BaseModel):
    latest_date: str
    universe: int            # 起始宇宙（全市场股票数）
    after_raw_filter: int    # 原始条件过滤后
    skipped: int             # 指标数据不足被跳过
    total: int               # 全部条件命中数（limit 前）
    elapsed_ms: int
    cached: bool
    items: list[ScreenItem]
    conditions: list[ConditionIn]     # 回显请求条件


class FieldOut(BaseModel):
    name: str
    cn: str
    kind: Literal["raw", "indicator"]
    unit: str


class OpOut(BaseModel):
    op: str
    cn: str


class FieldsOut(BaseModel):
    fields: list[FieldOut]
    ops: list[OpOut]
    default_limit: int
    max_limit: int
    latest_date: str
    note: str


# ---------------- 回测（S1-D） ----------------


class BacktestIn(BaseModel):
    """双均线回测请求：单股票、日频、全仓。"""

    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    strategy: Literal["ma_cross"] = "ma_cross"
    fast: int = Field(5, ge=2, le=120)          # 快线窗口
    slow: int = Field(20, ge=3, le=250)         # 慢线窗口（需 fast < slow，service 层校验）
    start: str | None = None                    # 回测区间 YYYY-MM-DD（含端点）
    end: str | None = None
    initial_cash: float = Field(100_000, gt=0)


class EquityPoint(BaseModel):
    date: str
    nav: float          # 净值（初始资金 = 1）
    drawdown: float     # 相对历史最高净值的回撤（≤0 小数，如 -0.12）


class TradeOut(BaseModel):
    date: str
    side: Literal["buy", "sell"]
    price: float
    shares: int
    amount: float
    fee: float          # 佣金 + 印花税（卖出）
    cash_after: float


class MetricsOut(BaseModel):
    final_nav: float
    total_return: float          # 小数，0.23 = +23%
    annual_return: float | None  # 按 252 交易日年化
    max_drawdown: float          # ≤0 小数
    sharpe: float | None         # 无风险利率取 0
    win_rate: float | None       # 已平仓轮次胜率
    trade_count: int             # 已平仓轮次（期末未平仓不计）
    days: int                    # 回测区间交易日数
    start_date: str
    end_date: str


class BacktestOut(BaseModel):
    code: str
    name: str
    strategy: str
    fast: int
    slow: int
    initial_cash: float
    metrics: MetricsOut
    equity: list[EquityPoint]
    trades: list[TradeOut]
    note: str                    # 口径说明（不复权/费用/T+1）


# ---------------- Chat / Agent（S2-C） ----------------


class ChatIn(BaseModel):
    """单轮问答请求：自然语言问题（去首尾空白后非空）。"""

    question: str = Field(min_length=1, max_length=500, description="≤500 字自然语言问题")

    @field_validator("question")
    @classmethod
    def _strip_question(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("问题不能为空")
        return value


class ChatOut(BaseModel):
    """单轮问答响应：Markdown 简报 + 工具调用轨迹 + 数据口径。"""

    answer: str
    tool_trace: list[ToolTrace] = Field(default_factory=list)
    data_quality: str = ""       # 最后一个成功工具的口径标注（兜底）
    elapsed_ms: int               # 服务端耗时（含 LLM 与工具）
    model: str = ""               # 本次使用的模型名，如 deepseek-chat
