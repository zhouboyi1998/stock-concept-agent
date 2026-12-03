/**
 * 市场概览页（V0）—— 数据源：GET /api/market/overview
 * 指标卡（口径与 CLI status 一致）+ 涨跌幅分布 + 涨跌统计 + 成交额/换手率 TOP20。
 */
import { Alert, Card, Col, Row, Spin, Statistic } from 'antd'
import ReactECharts from 'echarts-for-react'
import type { EChartsOption } from 'echarts'
import { useMarketOverview } from '../../api/hooks'
import type { DistributionItem } from '../../api/types'
import MetricCard from '../../components/MetricCard'
import RankTable from '../../components/RankTable'
import { DOWN, UP, errText, formatBytes } from '../../utils/format'

function distributionOption(items: DistributionItem[]): EChartsOption {
  return {
    grid: { left: 48, right: 16, top: 28, bottom: 28 },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    xAxis: {
      type: 'category',
      data: items.map((i) => i.label),
      axisLabel: { fontSize: 11 },
      axisLine: { lineStyle: { color: '#999' } },
    },
    yAxis: { type: 'value', splitLine: { lineStyle: { color: '#eee' } } },
    series: [
      {
        name: '家数',
        type: 'bar',
        barMaxWidth: 30,
        data: items.map((item, idx) => ({
          value: item.count,
          // 后端 12 档顺序：前 6 档为负区间（绿），后 6 档为正区间（红）
          itemStyle: { color: idx < 6 ? DOWN : UP },
        })),
      },
    ],
  }
}

export default function MarketOverview() {
  const { data, isLoading, isError, error } = useMarketOverview()

  if (isError) {
    return (
      <Alert
        type="error"
        showIcon
        message="市场概览加载失败"
        description={errText(error)}
      />
    )
  }

  if (isLoading || !data) {
    return (
      <Card style={{ padding: 64, textAlign: 'center' }}>
        <Spin size="large" />
        <div style={{ marginTop: 16, color: '#999' }}>
          正在聚合全市场数据（首次约 10~15 秒），请稍候…
        </div>
      </Card>
    )
  }

  const { cards, breadth, distribution, top_amount, top_turnover, new_highs, new_lows } =
    data

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* 指标卡：与 CLI status 同口径 */}
      <Row gutter={[16, 16]}>
        <Col xs={12} md={6}>
          <MetricCard title="最新交易日" value={cards.latest_date} />
        </Col>
        <Col xs={12} md={6}>
          <MetricCard title="股票数" value={cards.stock_count.toLocaleString()} />
        </Col>
        <Col xs={12} md={6}>
          <MetricCard
            title="日线总行数"
            value={cards.total_rows.toLocaleString()}
          />
        </Col>
        <Col xs={12} md={6}>
          <MetricCard title="数据体积" value={formatBytes(cards.data_size_bytes)} />
        </Col>
      </Row>

      {/* 涨跌幅分布 + 涨跌统计 */}
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={15}>
          <Card title="涨跌幅分布（家数）" size="small">
            <ReactECharts
              option={distributionOption(distribution)}
              style={{ height: 300, width: '100%' }}
              notMerge
            />
          </Card>
        </Col>
        <Col xs={24} lg={9}>
          <Card title="涨跌统计" size="small">
            <Row gutter={[8, 8]}>
              <Col span={8}>
                <Statistic title="上涨" value={breadth.up} valueStyle={{ color: UP }} />
              </Col>
              <Col span={8}>
                <Statistic title="下跌" value={breadth.down} valueStyle={{ color: DOWN }} />
              </Col>
              <Col span={8}>
                <Statistic title="平盘" value={breadth.flat} />
              </Col>
              <Col span={8}>
                <Statistic
                  title="涨停(≥9.8%)"
                  value={breadth.limit_up}
                  valueStyle={{ color: UP }}
                />
              </Col>
              <Col span={8}>
                <Statistic
                  title="跌停(≤-9.8%)"
                  value={breadth.limit_down}
                  valueStyle={{ color: DOWN }}
                />
              </Col>
              <Col span={8}>
                <Statistic title="20日新高" value={new_highs} valueStyle={{ color: UP }} />
              </Col>
              <Col span={8}>
                <Statistic title="20日新低" value={new_lows} valueStyle={{ color: DOWN }} />
              </Col>
            </Row>
          </Card>
        </Col>
      </Row>

      {/* 双榜单 */}
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={12}>
          <Card title="成交额 TOP20" size="small">
            <RankTable data={top_amount} metric="amount" />
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title="换手率 TOP20" size="small">
            <RankTable data={top_turnover} metric="turnover" />
          </Card>
        </Col>
      </Row>
    </div>
  )
}
