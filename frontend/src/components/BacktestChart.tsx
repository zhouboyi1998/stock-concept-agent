/**
 * 回测净值/回撤双联图 —— 上图净值曲线（初始=1 参考线），下图回撤面积，
 * tooltip 与缩放（inside + slider）跨图联动。
 *
 * 数据源自 POST /api/backtest/run 的 equity（初始资金 = 1，drawdown ≤ 0 小数）。
 */
import ReactECharts from 'echarts-for-react'
import type { EChartsOption } from 'echarts'
import type { EquityPoint } from '../api/types'
import { DOWN, UP } from '../utils/format'

interface Props {
  equity: EquityPoint[]
  height?: number
}

export default function BacktestChart({ equity, height = 460 }: Props) {
  const dates = equity.map((p) => p.date)
  const navs = equity.map((p) => p.nav)
  // 回撤转百分比，便于阅读
  const drawdowns = equity.map((p) => Number((p.drawdown * 100).toFixed(2)))

  // 期末净值 ≥ 1 → 盈利色（红），否则绿色
  const lastNav = navs.length ? navs[navs.length - 1] : 1
  const navColor = lastNav >= 1 ? UP : DOWN

  const option: EChartsOption = {
    animation: false,
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'cross' },
      formatter: (params) => {
        const list = (Array.isArray(params) ? params : [params]) as Array<{
          axisValue?: string
          seriesName?: string
          data?: unknown
        }>
        const date = list[0]?.axisValue ?? ''
        const lines = list.map((p) => {
          const v = typeof p.data === 'number' ? p.data : Number(p.data)
          const text =
            p.seriesName === '回撤' ? `${v.toFixed(2)}%` : v.toFixed(4)
          return `${p.seriesName}: ${text}`
        })
        return [date, ...lines].join('<br/>')
      },
    },
    axisPointer: { link: [{ xAxisIndex: 'all' }] },
    legend: { top: 0, data: ['净值', '回撤'] },
    grid: [
      { left: 64, right: 20, top: 32, height: '52%' },
      { left: 64, right: 20, top: '72%', height: '18%' },
    ],
    xAxis: [
      {
        type: 'category',
        data: dates,
        gridIndex: 0,
        boundaryGap: false,
        axisLabel: { show: false },
        axisLine: { lineStyle: { color: '#999' } },
      },
      {
        type: 'category',
        data: dates,
        gridIndex: 1,
        boundaryGap: false,
        axisLine: { lineStyle: { color: '#999' } },
      },
    ],
    yAxis: [
      {
        scale: true,
        gridIndex: 0,
        splitLine: { lineStyle: { color: '#eee' } },
      },
      {
        gridIndex: 1,
        max: 0,
        axisLabel: { formatter: '{value}%' },
        splitLine: { show: false },
      },
    ],
    dataZoom: [
      { type: 'inside', xAxisIndex: [0, 1] },
      { type: 'slider', xAxisIndex: [0, 1], bottom: 0, height: 18 },
    ],
    series: [
      {
        name: '净值',
        type: 'line',
        data: navs,
        showSymbol: false,
        lineStyle: { width: 1.6, color: navColor },
        itemStyle: { color: navColor },
        markLine: {
          silent: true,
          symbol: 'none',
          lineStyle: { color: '#999', type: 'dashed', width: 1 },
          label: { formatter: '初始净值', position: 'insideEndTop', fontSize: 10 },
          data: [{ yAxis: 1 }],
        },
      },
      {
        name: '回撤',
        type: 'line',
        xAxisIndex: 1,
        yAxisIndex: 1,
        data: drawdowns,
        showSymbol: false,
        lineStyle: { width: 1, color: DOWN },
        itemStyle: { color: DOWN },
        areaStyle: { color: 'rgba(20, 177, 67, 0.22)' },
      },
    ],
  }

  return (
    <ReactECharts
      option={option}
      style={{ height, width: '100%' }}
      notMerge
      lazyUpdate
    />
  )
}
