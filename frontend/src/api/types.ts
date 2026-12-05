/**
 * 后端契约类型 —— 与 backend/src/api/schemas.py 一一对应。
 * 修改端点字段时，两端必须同步更新。
 */

/** GET /api/health */
export interface HealthOut {
  status: string
  server_time: string
}

/** 市场概览：指标卡 */
export interface MetricCards {
  latest_date: string
  stock_count: number
  total_rows: number
  data_size_bytes: number
}

/** 市场概览：涨跌统计 */
export interface BreadthOut {
  up: number
  down: number
  flat: number
  limit_up: number
  limit_down: number
}

/** 市场概览：涨跌幅分布（12 档） */
export interface DistributionItem {
  label: string
  count: number
}

/** 榜单条目（成交额 / 换手率） */
export interface RankItem {
  code: string
  name: string
  close: number | null
  pct_chg: number | null
  amount: number | null
  turnover: number | null
}

/** GET /api/market/overview */
export interface MarketOverviewOut {
  cards: MetricCards
  breadth: BreadthOut
  distribution: DistributionItem[]
  top_amount: RankItem[]
  top_turnover: RankItem[]
  new_highs: number
  new_lows: number
}

/** 搜索命中项 */
export interface StockHit {
  code: string
  name: string
}

/** GET /api/stocks/search */
export interface SearchOut {
  items: StockHit[]
}

/** 单根日线（不复权） */
export interface BarOut {
  date: string
  open: number | null
  high: number | null
  low: number | null
  close: number | null
  volume: number | null
  amount: number | null
  turnover: number | null
  pct_chg: number | null
  ma5: number | null
  ma10: number | null
  ma20: number | null
  ma60: number | null
}

/** 个股区间统计 */
export interface StockInfoOut {
  code: string
  name: string
  latest_date: string
  close: number | null
  pct_chg: number | null
  turnover: number | null
  range_pct_chg: number | null
  volatility_annual: number | null
  range_high: number | null
  range_low: number | null
  rows: number
}

/** GET /api/stocks/{code}/daily */
export interface StockDailyOut {
  info: StockInfoOut
  bars: BarOut[]
}

/** 数据体检：停更个股 */
export interface StaleStock {
  code: string
  name: string
  last_date: string
  lag_days: number
}

/** GET /api/health/data */
export interface DataHealthOut {
  files: number
  total_rows: number
  data_size_bytes: number
  latest_bar_date: string
  stock_list_count: number
  stock_list_updated_at: string | null
  calendar_count: number
  calendar_latest: string | null
  stale_count: number
  stale_stocks: StaleStock[]
  failed_codes: string[]
  /** 最新交易日各字段缺失数，如 { close: 8, volume: 8 } */
  missing_stats: Record<string, number>
}

// ---------------- 选股筛选（S1-C） ----------------

/** 可筛选字段（原始行情 / 技术指标） */
export interface ScreenerField {
  name: string
  cn: string
  kind: 'raw' | 'indicator'
  unit: string
}

/** 比较操作符 */
export interface ScreenerOp {
  op: string
  cn: string
}

/** GET /api/screener/fields —— 驱动条件行表单 */
export interface ScreenFieldsOut {
  fields: ScreenerField[]
  ops: ScreenerOp[]
  default_limit: number
  max_limit: number
  latest_date: string
  note: string
}

/** 单个条件：数值（value）与字段（ref）二选一；between 的 value 为 [下限, 上限] */
export interface ScreenConditionIn {
  field: string
  op: string
  value?: number | number[] | null
  ref?: string | null
}

export interface ScreenOrderByIn {
  field: string
  desc: boolean
}

/** POST /api/screener/screen 请求体 */
export interface ScreenIn {
  conditions: ScreenConditionIn[]
  order_by?: ScreenOrderByIn[] | null
  limit?: number
}

/** 筛选结果行 */
export interface ScreenItem {
  code: string
  name: string
  close: number | null
  pct_chg: number | null
  turnover: number | null
  amount: number | null
  /** 条件/排序涉及的其余字段值（含指标），键为字段名 */
  values: Record<string, number | null>
}

/** POST /api/screener/screen 响应 */
export interface ScreenOut {
  latest_date: string
  universe: number
  after_raw_filter: number
  skipped: number
  total: number
  elapsed_ms: number
  cached: boolean
  items: ScreenItem[]
  conditions: ScreenConditionIn[]
}

// ---------------- 策略回测（S1-E） ----------------

/** POST /api/backtest/run 请求体（单股票、日频、全仓） */
export interface BacktestIn {
  code: string
  strategy: 'ma_cross'
  fast: number
  slow: number
  start?: string | null
  end?: string | null
  initial_cash: number
}

/** 净值曲线点（初始资金 = 1） */
export interface EquityPoint {
  date: string
  nav: number
  /** 回撤（≤0 小数，如 -0.12） */
  drawdown: number
}

/** 交易明细 */
export interface TradeOut {
  date: string
  side: 'buy' | 'sell'
  price: number
  shares: number
  amount: number
  fee: number
  cash_after: number
}

/** 绩效指标（小数口径，0.23 = +23%） */
export interface MetricsOut {
  final_nav: number
  total_return: number
  annual_return: number | null
  max_drawdown: number
  sharpe: number | null
  win_rate: number | null
  trade_count: number
  days: number
  start_date: string
  end_date: string
}

/** POST /api/backtest/run 响应 */
export interface BacktestOut {
  code: string
  name: string
  strategy: string
  fast: number
  slow: number
  initial_cash: number
  metrics: MetricsOut
  equity: EquityPoint[]
  trades: TradeOut[]
  /** 口径说明（不复权/费用/T+1） */
  note: string
}

// ---------------- 智能问答 / Agent（S2-D） ----------------

/** 单步工具调用轨迹（Collapse 面板展示） */
export interface ToolTrace {
  step: number
  tool: string
  args: Record<string, unknown>
  ok: boolean
  /** 结果一句话摘要 */
  brief: string
  elapsed_ms: number
}

/** POST /api/chat 请求体 */
export interface ChatIn {
  question: string
}

/** POST /api/chat 响应：Markdown 简报 + 工具轨迹 + 数据口径 */
export interface ChatOut {
  answer: string
  tool_trace: ToolTrace[]
  /** 最后一个成功工具的口径标注（兜底） */
  data_quality: string
  elapsed_ms: number
  model: string
}
