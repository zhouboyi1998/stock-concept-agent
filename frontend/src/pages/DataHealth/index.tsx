/**
 * 数据体检页（V0）—— 数据源：GET /api/health/data
 * 数据集概况（与 CLI status 同口径）+ 停更清单 + 抓取失败清单 + 最新日字段缺失统计。
 */
import {
  Alert,
  Card,
  Col,
  Descriptions,
  Empty,
  Row,
  Spin,
  Table,
  Tag,
  Tooltip,
} from 'antd'
import type { TableColumnsType } from 'antd'
import { useDataHealth } from '../../api/hooks'
import type { StaleStock } from '../../api/types'
import { errText, formatBytes } from '../../utils/format'

const FIELD_NAMES: Record<string, string> = {
  open: '开盘价',
  high: '最高价',
  low: '最低价',
  close: '收盘价',
  preclose: '昨收价',
  volume: '成交量',
  amount: '成交额',
  turnover: '换手率',
  pct_chg: '涨跌幅',
}

const staleColumns: TableColumnsType<StaleStock> = [
  { title: '代码', dataIndex: 'code', width: 90 },
  { title: '名称', dataIndex: 'name', width: 120, ellipsis: true },
  {
    title: '最后交易日',
    dataIndex: 'last_date',
    width: 120,
    render: (v: string) => v,
  },
  {
    title: '落后天数',
    dataIndex: 'lag_days',
    width: 100,
    align: 'right',
    render: (v: number) => (
      <Tag color={v > 5 ? 'error' : 'warning'}>{v} 天</Tag>
    ),
  },
]

export default function DataHealth() {
  const { data, isLoading, isError, error } = useDataHealth()

  if (isError) {
    return (
      <Alert
        type="error"
        showIcon
        message="数据体检加载失败"
        description={errText(error)}
      />
    )
  }

  if (isLoading || !data) {
    return (
      <Card style={{ padding: 64, textAlign: 'center' }}>
        <Spin size="large" />
        <div style={{ marginTop: 16, color: '#999' }}>
          正在扫描本地数据集（首次约 10 秒），请稍候…
        </div>
      </Card>
    )
  }

  const missingEntries = Object.entries(data.missing_stats)
  const hasMissing = missingEntries.some(([, v]) => v > 0)

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* 数据集概况 */}
      <Card title="数据集概况" size="small">
        <Descriptions
          bordered
          size="small"
          column={{ xs: 1, sm: 2, lg: 3 }}
          items={[
            {
              key: 'rows',
              label: '日线总行数',
              children: data.total_rows.toLocaleString(),
            },
            { key: 'files', label: 'Parquet 文件数', children: data.files.toLocaleString() },
            { key: 'size', label: '数据体积', children: formatBytes(data.data_size_bytes) },
            { key: 'latest', label: '最新交易日', children: data.latest_bar_date },
            {
              key: 'stocks',
              label: '股票列表',
              children: `${data.stock_list_count.toLocaleString()} 只`,
            },
            {
              key: 'stocks_upd',
              label: '列表更新时间',
              children: data.stock_list_updated_at ?? '-',
            },
            {
              key: 'cal',
              label: '交易日历',
              children: `${data.calendar_count.toLocaleString()} 条`,
            },
            {
              key: 'cal_latest',
              label: (
                <Tooltip title="日历含预排的未来日期，此为日历覆盖上限，并非最新交易日">
                  <span style={{ borderBottom: '1px dashed #999', cursor: 'help' }}>
                    日历覆盖至
                  </span>
                </Tooltip>
              ),
              children: data.calendar_latest ?? '-',
            },
            {
              key: 'stale',
              label: '停更股票',
              children:
                data.stale_count > 0 ? (
                  <Tag color="warning">{data.stale_count} 只</Tag>
                ) : (
                  <Tag color="success">0 只</Tag>
                ),
            },
          ]}
        />
      </Card>

      {/* 停更清单 */}
      <Card
        title={`停更清单（最后交易日落后于 ${data.latest_bar_date}）`}
        size="small"
      >
        {data.stale_stocks.length > 0 ? (
          <Table<StaleStock>
            rowKey="code"
            size="small"
            columns={staleColumns}
            dataSource={data.stale_stocks}
            pagination={{ pageSize: 10, hideOnSinglePage: true }}
          />
        ) : (
          <Empty description="全部股票数据均已更新到最新交易日" />
        )}
      </Card>

      {/* 失败清单 + 缺失统计 */}
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={10}>
          <Card
            title={`抓取失败清单（${data.failed_codes.length}）`}
            size="small"
            style={{ height: '100%' }}
          >
            {data.failed_codes.length > 0 ? (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                {data.failed_codes.map((code) => (
                  <Tag key={code} color="error">
                    {code}
                  </Tag>
                ))}
              </div>
            ) : (
              <Empty description="最近一次更新无抓取失败" image={Empty.PRESENTED_IMAGE_SIMPLE} />
            )}
          </Card>
        </Col>
        <Col xs={24} lg={14}>
          <Card title="最新交易日字段缺失统计（当日截面）" size="small" style={{ height: '100%' }}>
            {hasMissing ? (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                {missingEntries.map(([field, count]) => (
                  <Tag key={field} color={count > 0 ? 'warning' : 'default'}>
                    {FIELD_NAMES[field] ?? field}：{count}
                  </Tag>
                ))}
              </div>
            ) : (
              <Empty
                description="最新交易日各字段均无缺失"
                image={Empty.PRESENTED_IMAGE_SIMPLE}
              />
            )}
          </Card>
        </Col>
      </Row>
    </div>
  )
}
