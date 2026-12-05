/**
 * 路由表 —— V0 三页 + S1 分析两页 + S2 智能问答：
 *   /            市场概览
 *   /stocks      个股行情（支持 ?code=600519 直达）
 *   /screener    选股筛选（S1-C）
 *   /backtest    策略回测（S1-E）
 *   /chat        AI 问答（S2-D）
 *   /data-health 数据体检
 */
import { createBrowserRouter, Navigate } from 'react-router-dom'
import AppLayout from './layouts/AppLayout'
import Backtest from './pages/Backtest'
import Chat from './pages/Chat'
import DataHealth from './pages/DataHealth'
import MarketOverview from './pages/MarketOverview'
import Screener from './pages/Screener'
import StockDetail from './pages/StockDetail'

export const router = createBrowserRouter([
  {
    path: '/',
    element: <AppLayout />,
    children: [
      { index: true, element: <MarketOverview /> },
      { path: 'stocks', element: <StockDetail /> },
      { path: 'screener', element: <Screener /> },
      { path: 'backtest', element: <Backtest /> },
      { path: 'chat', element: <Chat /> },
      { path: 'data-health', element: <DataHealth /> },
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
])
