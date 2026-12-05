/**
 * TanStack Query hooks —— 与 api/client.ts 的函数一一对应。
 * queryKey 约定：[模块, 资源, ...参数]。
 */
import { useMutation, useQuery } from '@tanstack/react-query'
import {
  fetchDataHealth,
  fetchHealth,
  fetchMarketOverview,
  fetchScreenerFields,
  fetchStockDaily,
  runBacktest,
  runChat,
  runScreen,
  searchStocks,
} from './client'

/** 服务健康检查（不缓存太久，用于 Header 状态点） */
export const useHealth = () =>
  useQuery({
    queryKey: ['health'],
    queryFn: fetchHealth,
    staleTime: 30_000,
    refetchInterval: 60_000,
  })

/** 市场概览（服务端已缓存，前端再兜一层） */
export const useMarketOverview = () =>
  useQuery({
    queryKey: ['market', 'overview'],
    queryFn: fetchMarketOverview,
    staleTime: 60_000,
  })

/** 股票搜索（空串不发起请求） */
export const useStockSearch = (q: string, limit = 20) =>
  useQuery({
    queryKey: ['stocks', 'search', q, limit],
    queryFn: () => searchStocks(q, limit),
    enabled: q.trim().length > 0,
    staleTime: 30_000,
  })

/** 个股日线（code 为空不发起请求） */
export const useStockDaily = (
  code: string | null,
  range?: { start?: string; end?: string },
) =>
  useQuery({
    queryKey: ['stocks', code, 'daily', range?.start ?? null, range?.end ?? null],
    queryFn: () => fetchStockDaily(code as string, range),
    enabled: !!code,
    staleTime: 60_000,
  })

/** 数据体检 */
export const useDataHealth = () =>
  useQuery({
    queryKey: ['health', 'data'],
    queryFn: fetchDataHealth,
    staleTime: 60_000,
  })

/** 筛选器字段目录（基本静态，缓存 5 分钟） */
export const useScreenerFields = () =>
  useQuery({
    queryKey: ['screener', 'fields'],
    queryFn: fetchScreenerFields,
    staleTime: 5 * 60_000,
  })

/** 执行筛选（用户点“开始筛选”触发，用 mutation 而非 query） */
export const useScreen = () => useMutation({ mutationFn: runScreen })

/** 运行回测（用户点“运行回测”触发，用 mutation 而非 query） */
export const useBacktest = () => useMutation({ mutationFn: runBacktest })

/** 单轮自然语言问答（点击发送触发，用 mutation） */
export const useChat = () => useMutation({ mutationFn: runChat })
