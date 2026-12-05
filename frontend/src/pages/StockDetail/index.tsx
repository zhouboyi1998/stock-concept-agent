/**
 * 个股行情页（V0）—— 数据源：
 *   GET /api/stocks/search?q=        搜索选股
 *   GET /api/stocks/{code}/daily     K线与区间统计（不复权，默认近 250 个交易日）
 * 支持 ?code=600519 直达（供筛选结果页跳转）。
 */
import { useState } from 'react'
import {
  Alert,
  AutoComplete,
  Card,
  Col,
  Row,
  Spin,
  Tag,
  Typography,
} from 'antd'
import { useSearchParams } from 'react-router-dom'
import { useStockDaily, useStockSearch } from '../../api/hooks'
import KlineChart from '../../components/KlineChart'
import MetricCard from '../../components/MetricCard'
import {
  colorOf,
  DOWN,
  errText,
  formatPct,
  UP,
} from '../../utils/format'

const DEFAULT_CODE = '600519'

export default function StockDetail() {
  const [searchParams, setSearchParams] = useSearchParams()
  const code = searchParams.get('code') ?? DEFAULT_CODE
  const setCode = (value: string) => setSearchParams({ code: value }, { replace: true })
  const [keyword, setKeyword] = useState('')

  const { data: search } = useStockSearch(keyword)
  const { data, isLoading, isError, error } = useStockDaily(code)

  const options = (search?.items ?? []).map((it) => ({
    value: it.code,
    label: `${it.name}（${it.code}）`,
  }))

  const info = data?.info

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* 搜索与股票信息头 */}
      <Card size="small">
        <AutoComplete
          style={{ width: 380, maxWidth: '100%' }}
          placeholder="输入代码或名称搜索，如 600519 / 茅台"
          options={options}
          onSearch={setKeyword}
          onSelect={(value) => setCode(value)}
          allowClear
        />
        {info && (
          <div style={{ marginTop: 12 }}>
            <Typography.Title level={4} style={{ margin: 0, display: 'inline' }}>
              {info.name}
            </Typography.Title>
            <Typography.Text type="secondary" style={{ marginLeft: 8 }}>
              {info.code}
            </Typography.Text>
            <Tag style={{ marginLeft: 12 }}>{info.latest_date}</Tag>
            <Typography.Text type="secondary" style={{ marginLeft: 8, fontSize: 12 }}>
              区间 {info.rows} 个交易日 · 不复权
            </Typography.Text>
          </div>
        )}
      </Card>

      {isError && (
        <Alert
          type="error"
          showIcon
          message="个股数据加载失败"
          description={errText(error)}
        />
      )}

      {isLoading && (
        <Card style={{ padding: 48, textAlign: 'center' }}>
          <Spin size="large" />
        </Card>
      )}

      {info && !isLoading && (
        <>
          {/* 区间统计卡 */}
          <Row gutter={[16, 16]}>
            <Col xs={12} md={6} xl={3}>
              <MetricCard
                title="最新收盘"
                value={info.close?.toFixed(2) ?? '-'}
                valueColor={colorOf(info.pct_chg)}
              />
            </Col>
            <Col xs={12} md={6} xl={3}>
              <MetricCard
                title="涨跌幅"
                value={formatPct(info.pct_chg)}
                valueColor={colorOf(info.pct_chg)}
              />
            </Col>
            <Col xs={12} md={6} xl={3}>
              <MetricCard title="换手率" value={formatPct(info.turnover, false)} />
            </Col>
            <Col xs={12} md={6} xl={3}>
              <MetricCard
                title="区间涨跌幅"
                value={formatPct(info.range_pct_chg)}
                valueColor={colorOf(info.range_pct_chg)}
              />
            </Col>
            <Col xs={12} md={6} xl={3}>
              <MetricCard
                title="年化波动率"
                value={formatPct(info.volatility_annual, false)}
              />
            </Col>
            <Col xs={12} md={6} xl={3}>
              <MetricCard
                title="区间最高"
                value={info.range_high?.toFixed(2) ?? '-'}
                valueColor={UP}
              />
            </Col>
            <Col xs={12} md={6} xl={3}>
              <MetricCard
                title="区间最低"
                value={info.range_low?.toFixed(2) ?? '-'}
                valueColor={DOWN}
              />
            </Col>
          </Row>

          {/* K线 */}
          <Card title="日K线（含 MA5/10/20/60 与成交量）" size="small">
            <KlineChart bars={data.bars} />
          </Card>
        </>
      )}
    </div>
  )
}
