/**
 * 路由表 —— V0 三页：
 *   /            市场概览
 *   /stocks      个股行情
 *   /data-health 数据体检
 */
import { createBrowserRouter, Navigate } from 'react-router-dom'
import AppLayout from './layouts/AppLayout'
import DataHealth from './pages/DataHealth'
import MarketOverview from './pages/MarketOverview'
import StockDetail from './pages/StockDetail'

export const router = createBrowserRouter([
  {
    path: '/',
    element: <AppLayout />,
    children: [
      { index: true, element: <MarketOverview /> },
      { path: 'stocks', element: <StockDetail /> },
      { path: 'data-health', element: <DataHealth /> },
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
])
