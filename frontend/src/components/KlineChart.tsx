/**
 * K线图组件 —— 主图蜡烛（红涨绿跌）+ MA5/10/20/60 均线，
 * 副图成交量柱，支持缩放（inside + slider）。
 *
 * 数据源自 GET /api/stocks/{code}/daily 的 bars（不复权）。
 */
import ReactECharts from 'echarts-for-react'
import type { EChartsOption } from 'echarts'
import type { BarOut } from '../api/types'

/** A股配色：红涨绿跌 */
const UP = '#ef232a'
const DOWN = '#14b143'

const MA_CONFIG: Array<{ key: keyof BarOut; label: string; color: string }> = [
  { key: 'ma5', label: 'MA5', color: '#f6bd16' },
  { key: 'ma10', label: 'MA10', color: '#5b8ff9' },
  { key: 'ma20', label: 'MA20', color: '#e8684a' },
  { key: 'ma60', label: 'MA60', color: '#9270ca' },
]

function formatVolume(v: number): string {
  if (v >= 1e8) return `${(v / 1e8).toFixed(1)}亿`
  if (v >= 1e4) return `${(v / 1e4).toFixed(1)}万`
  return String(v)
}

interface Props {
  bars: BarOut[]
  height?: number
}

export default function KlineChart({ bars, height = 520 }: Props) {
  const dates = bars.map((b) => b.date)
  // ECharts candlestick 数据格式：[open, close, low, high]
  const candles = bars.map((b) => [b.open, b.close, b.low, b.high])
  const volumes = bars.map((b) => ({
    value: b.volume ?? 0,
    itemStyle: {
      color: (b.close ?? 0) >= (b.open ?? 0) ? UP : DOWN,
    },
  }))

  const option: EChartsOption = {
    animation: false,
    legend: {
      top: 0,
      data: ['K线', ...MA_CONFIG.map((m) => m.label)],
    },
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'cross' },
      // 保持默认：显示各 series 数值
    },
    axisPointer: {
      link: [{ xAxisIndex: 'all' }],
    },
    grid: [
      { left: 64, right: 20, top: 32, height: '56%' },
      { left: 64, right: 20, top: '73%', height: '17%' },
    ],
    xAxis: [
      {
        type: 'category',
        data: dates,
        gridIndex: 0,
        boundaryGap: true,
        axisLabel: { show: false },
        axisLine: { lineStyle: { color: '#999' } },
      },
      {
        type: 'category',
        data: dates,
        gridIndex: 1,
        boundaryGap: true,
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
        splitNumber: 2,
        axisLabel: { formatter: (v: number) => formatVolume(v) },
        splitLine: { show: false },
      },
    ],
    dataZoom: [
      { type: 'inside', xAxisIndex: [0, 1], start: 60, end: 100 },
      {
        type: 'slider',
        xAxisIndex: [0, 1],
        bottom: 0,
        height: 18,
        start: 60,
        end: 100,
      },
    ],
    series: [
      {
        name: 'K线',
        type: 'candlestick',
        data: candles,
        itemStyle: {
          color: UP,
          color0: DOWN,
          borderColor: UP,
          borderColor0: DOWN,
        },
      },
      ...MA_CONFIG.map((m) => ({
        name: m.label,
        type: 'line' as const,
        data: bars.map((b) => {
          const v = b[m.key]
          return typeof v === 'number' ? v : null
        }),
        smooth: true,
        showSymbol: false,
        lineStyle: { width: 1, color: m.color },
        itemStyle: { color: m.color },
      })),
      {
        name: '成交量',
        type: 'bar',
        xAxisIndex: 1,
        yAxisIndex: 1,
        data: volumes,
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
