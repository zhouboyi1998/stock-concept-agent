/**
 * 榜单表格 —— 市场概览的成交额 / 换手率 TOP20 通用表格。
 * 红涨绿跌着色，成交额按「亿」展示。
 */
import { Table } from 'antd'
import type { TableColumnsType } from 'antd'
import type { RankItem } from '../api/types'

const UP = '#ef232a'
const DOWN = '#14b143'

interface Props {
  data: RankItem[]
  metric: 'amount' | 'turnover'
  loading?: boolean
}

export default function RankTable({ data, metric, loading = false }: Props) {
  const columns: TableColumnsType<RankItem> = [
    {
      title: '#',
      width: 46,
      align: 'center',
      render: (_v, _r, index) => index + 1,
    },
    { title: '代码', dataIndex: 'code', width: 78 },
    { title: '名称', dataIndex: 'name', width: 96, ellipsis: true },
    {
      title: '现价',
      dataIndex: 'close',
      width: 80,
      align: 'right',
      render: (v: number | null) => (v == null ? '-' : v.toFixed(2)),
    },
    {
      title: '涨跌幅',
      dataIndex: 'pct_chg',
      width: 88,
      align: 'right',
      render: (v: number | null) =>
        v == null ? (
          '-'
        ) : (
          <span style={{ color: v >= 0 ? UP : DOWN }}>
            {v > 0 ? '+' : ''}
            {v.toFixed(2)}%
          </span>
        ),
    },
    metric === 'amount'
      ? {
          title: '成交额(亿)',
          dataIndex: 'amount',
          align: 'right' as const,
          render: (v: number | null) => (v == null ? '-' : (v / 1e8).toFixed(2)),
        }
      : {
          title: '换手率(%)',
          dataIndex: 'turnover',
          align: 'right' as const,
          render: (v: number | null) => (v == null ? '-' : v.toFixed(2)),
        },
  ]

  return (
    <Table<RankItem>
      rowKey="code"
      size="small"
      columns={columns}
      dataSource={data}
      loading={loading}
      pagination={false}
      scroll={{ y: 420 }}
    />
  )
}
