/**
 * HTTP 客户端 —— 开发环境经 Vite proxy（/api → http://127.0.0.1:8000），
 * 生产环境同源部署，因此 baseURL 固定为相对路径 /api。
 */
import axios from 'axios'
import type {
  DataHealthOut,
  HealthOut,
  MarketOverviewOut,
  ScreenFieldsOut,
  ScreenIn,
  ScreenOut,
  SearchOut,
  StockDailyOut,
} from './types'

export const http = axios.create({
  baseURL: '/api',
  // 全市场首次聚合需 10~15s（之后走服务端缓存），留足余量
  timeout: 120_000,
})

export const fetchHealth = () =>
  http.get<HealthOut>('/health').then((r) => r.data)

export const fetchMarketOverview = () =>
  http.get<MarketOverviewOut>('/market/overview').then((r) => r.data)

export const searchStocks = (q: string, limit = 20) =>
  http.get<SearchOut>('/stocks/search', { params: { q, limit } }).then((r) => r.data)

export const fetchStockDaily = (
  code: string,
  range?: { start?: string; end?: string },
) =>
  http
    .get<StockDailyOut>(`/stocks/${code}/daily`, { params: range })
    .then((r) => r.data)

export const fetchDataHealth = () =>
  http.get<DataHealthOut>('/health/data').then((r) => r.data)

export const fetchScreenerFields = () =>
  http.get<ScreenFieldsOut>('/screener/fields').then((r) => r.data)

/** 全市场筛选：首次计算需 10~15s（之后服务端缓存 60s） */
export const runScreen = (payload: ScreenIn) =>
  http.post<ScreenOut>('/screener/screen', payload).then((r) => r.data)
