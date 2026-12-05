/**
 * 策略回测页（S1-E）—— 数据源：
 *   GET  /api/stocks/search       股票搜索
 *   POST /api/backtest/run        双均线回测（单股票、日频、全仓）
 *
 * 交互：参数表单（股票 / 快慢线 / 区间 / 本金）→ 运行 → 绩效卡 + 净值/回撤图 + 交易明细。
 * 注意：A 股一手 100 股，本金不足一手时不会建仓（如茅台约 17 万/手）。
 */
import { useMemo, useState } from 'react'
import {
  Alert,
  AutoComplete,
  Button,
  Card,
  Col,
  DatePicker,
  Divider,
  Empty,
  InputNumber,
  Row,
  Space,
  Table,
  Tag,
  Typography,
} from 'antd'
import type { TableColumnsType } from 'antd'
import { PlayCircleOutlined } from '@ant-design/icons'
import type { Dayjs } from 'dayjs'
import { useBacktest, useStockSearch } from '../../api/hooks'
import type { BacktestIn, TradeOut } from '../../api/types'
import BacktestChart from '../../components/BacktestChart'
import MetricCard from '../../components/MetricCard'
import { colorOf, DOWN, errText, formatBig, formatPct } from '../../utils/format'

const { RangePicker } = DatePicker

/** 绩效卡百分比：小数 → 百分比字符串（null → '-'） */
const pct = (v: number | null | undefined): string =>
  v == null ? '-' : formatPct(v * 100)

export default function Backtest() {
  const [code, setCode] = useState('600519')
  const [keyword, setKeyword] = useState('')
  const [fast, setFast] = useState(5)
  const [slow, setSlow] = useState(20)
  const [range, setRange] = useState<[Dayjs | null, Dayjs | null] | null>(null)
  const [initialCash, setInitialCash] = useState<number | null>(1_000_000)
  const [hint, setHint] = useState<string | null>(null)

  const { data: search } = useStockSearch(keyword)
  const backtest = useBacktest()

  const options = (search?.items ?? []).map((it) => ({
    value: it.code,
    label: `${it.name}（${it.code}）`,
  }))

  // ---------------- 提交 ----------------

  const validate = (): string | null => {
    if (!/^\d{6}$/.test(code)) return '请输入 6 位股票代码，或从下拉列表选择'
    if (fast < 2) return '快线窗口至少为 2'
    if (slow < 3) return '慢线窗口至少为 3'
    if (fast >= slow) return '快线窗口必须小于慢线窗口'
    if (!initialCash || initialCash <= 0) return '初始资金必须为正数'
    if (range?.[0] && range?.[1] && range[0].isAfter(range[1])) {
      return '开始日期不能晚于结束日期'
    }
    return null
  }

  const handleRun = () => {
    const err = validate()
    setHint(err)
    if (err) return
    const payload: BacktestIn = {
      code,
      strategy: 'ma_cross',
      fast,
      slow,
      start: range?.[0] ? range[0].format('YYYY-MM-DD') : null,
      end: range?.[1] ? range[1].format('YYYY-MM-DD') : null,
      initial_cash: initialCash as number,
    }
    backtest.mutate(payload)
  }

  // ---------------- 交易明细表 ----------------

  const tradeColumns = useMemo<TableColumnsType<TradeOut>>(
    () => [
      { title: '日期', dataIndex: 'date', width: 110 },
      {
        title: '方向',
        dataIndex: 'side',
        width: 80,
        render: (v: 'buy' | 'sell') =>
          v === 'buy' ? <Tag color="red">买入</Tag> : <Tag color="green">卖出</Tag>,
      },
      {
        title: '价格',
        dataIndex: 'price',
        align: 'right',
        render: (v: number) => v.toFixed(2),
      },
      {
        title: '股数',
        dataIndex: 'shares',
        align: 'right',
        render: (v: number) => v.toLocaleString(),
      },
      {
        title: '金额',
        dataIndex: 'amount',
        align: 'right',
        render: (v: number) => formatBig(v),
      },
      {
        title: '费用',
        dataIndex: 'fee',
        align: 'right',
        render: (v: number) => v.toFixed(2),
      },
      {
        title: '现金余额',
        dataIndex: 'cash_after',
        align: 'right',
        render: (v: number) => formatBig(v),
      },
    ],
    [],
  )

  const result = backtest.data
  const m = result?.metrics

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* 参数区 */}
      <Card size="small" title="回测参数">
        <Space direction="vertical" size="middle" style={{ width: '100%' }}>
          <Space wrap size={[12, 8]} align="center">
            <AutoComplete
              style={{ width: 260 }}
              placeholder="输入代码或名称搜索，如 600519 / 茅台"
              options={options}
              onSearch={setKeyword}
              onSelect={(value: string) => setCode(value)}
              defaultValue=""
              allowClear
            />
            <Space size={4}>
              <Typography.Text type="secondary">快线</Typography.Text>
              <InputNumber
                style={{ width: 80 }}
                min={2}
                max={120}
                value={fast}
                onChange={(v) => setFast(v ?? 5)}
              />
            </Space>
            <Space size={4}>
              <Typography.Text type="secondary">慢线</Typography.Text>
              <InputNumber
                style={{ width: 80 }}
                min={3}
                max={250}
                value={slow}
                onChange={(v) => setSlow(v ?? 20)}
              />
            </Space>
            <RangePicker
              value={range}
              onChange={(vals) => setRange(vals as [Dayjs | null, Dayjs | null] | null)}
              allowEmpty={[true, true]}
            />
            <Space size={4}>
              <Typography.Text type="secondary">初始资金</Typography.Text>
              <InputNumber
                style={{ width: 140 }}
                min={1000}
                step={100000}
                value={initialCash}
                onChange={(v) => setInitialCash(v)}
                formatter={(v) => `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ',')}
                parser={(v) => Number((v ?? '').replace(/,/g, ''))}
              />
            </Space>
            <Button
              type="primary"
              icon={<PlayCircleOutlined />}
              loading={backtest.isPending}
              onClick={handleRun}
            >
              运行回测
            </Button>
          </Space>

          <Space wrap size={[8, 8]}>
            <Tag>策略：双均线交叉（ma_cross）</Tag>
            <Tag>当前 {code || '-'}</Tag>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              MA 交叉信号次日开盘成交（T+1）；涨停不买/跌停不卖自动顺延；
              佣金万2.5 + 印花税0.05%（卖出）。A 股一手 100 股，本金不足一手不会建仓。
            </Typography.Text>
          </Space>

          {hint && <Alert type="warning" showIcon message={hint} />}
          {backtest.isError && (
            <Alert
              type="error"
              showIcon
              message="回测执行失败"
              description={errText(backtest.error)}
            />
          )}
        </Space>
      </Card>

      {/* 结果区 */}
      {!result && !backtest.isPending && (
        <Card size="small">
          <Empty description="配置参数后点击「运行回测」" />
        </Card>
      )}

      {backtest.isPending && (
        <Card size="small" style={{ padding: 32, textAlign: 'center' }}>
          <Typography.Text type="secondary">正在运行回测…</Typography.Text>
        </Card>
      )}

      {result && m && (
        <>
          <Card size="small">
            <Space wrap size={[8, 8]}>
              <Tag color="blue">
                {result.name}（{result.code}）
              </Tag>
              <Tag>
                区间 {m.start_date} ~ {m.end_date}
              </Tag>
              <Tag>
                MA{result.fast}/MA{result.slow} 交叉
              </Tag>
              <Tag>初始资金 {formatBig(result.initial_cash)}</Tag>
              <Tag>{m.days} 个交易日</Tag>
            </Space>
            <Divider style={{ margin: '8px 0' }} />
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {result.note}
            </Typography.Text>
          </Card>

          {/* 绩效卡 */}
          <Row gutter={[16, 16]}>
            <Col xs={12} md={8} xl={3}>
              <MetricCard
                title="总收益"
                value={pct(m.total_return)}
                valueColor={colorOf(m.total_return)}
              />
            </Col>
            <Col xs={12} md={8} xl={3}>
              <MetricCard
                title="年化收益"
                value={pct(m.annual_return)}
                valueColor={m.annual_return == null ? undefined : colorOf(m.annual_return)}
              />
            </Col>
            <Col xs={12} md={8} xl={3}>
              <MetricCard title="最大回撤" value={pct(m.max_drawdown)} valueColor={DOWN} />
            </Col>
            <Col xs={12} md={8} xl={3}>
              <MetricCard
                title="夏普比率"
                value={m.sharpe == null ? '-' : m.sharpe.toFixed(2)}
                valueColor={m.sharpe == null ? undefined : colorOf(m.sharpe)}
              />
            </Col>
            <Col xs={12} md={8} xl={3}>
              <MetricCard title="胜率" value={pct(m.win_rate)} />
            </Col>
            <Col xs={12} md={8} xl={3}>
              <MetricCard title="交易次数" value={`${m.trade_count} 轮`} />
            </Col>
            <Col xs={12} md={8} xl={3}>
              <MetricCard
                title="期末净值"
                value={m.final_nav.toFixed(4)}
                valueColor={colorOf(m.final_nav - 1)}
              />
            </Col>
          </Row>

          {/* 净值与回撤 */}
          <Card title="净值与回撤" size="small">
            <BacktestChart equity={result.equity} />
          </Card>

          {/* 交易明细 */}
          <Card
            title={`交易明细（共 ${result.trades.length} 笔）`}
            size="small"
          >
            <Table<TradeOut>
              rowKey={(r) => `${r.date}-${r.side}-${r.price}`}
              size="small"
              columns={tradeColumns}
              dataSource={result.trades}
              pagination={{ pageSize: 10, showSizeChanger: false, showTotal: (t) => `共 ${t} 笔` }}
              scroll={{ x: 'max-content' }}
              locale={{ emptyText: '区间内未产生交易（检查本金是否足够一手 / 区间是否过短）' }}
            />
          </Card>
        </>
      )}
    </div>
  )
}
