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
