/**
 * 选股筛选页（S1-C）—— 数据源：
 *   GET  /api/screener/fields   字段目录（28 字段 + 操作符），驱动表单动态渲染
 *   POST /api/screener/screen   执行筛选（条件间 AND；首次 10~15s，服务端缓存 60s）
 *
 * 交互：条件行（字段 / 操作符 / 数值·字段二选一 / between 区间）→ 排序 + 条数 →
 *       结果表格（红涨绿跌，点击行跳转个股行情页）。
 */
import { useMemo, useState } from 'react'
import {
  Alert,
  Button,
  Card,
  Divider,
  Empty,
  InputNumber,
  Segmented,
  Select,
  Space,
  Table,
  Tag,
  Typography,
} from 'antd'
import type { TableColumnsType } from 'antd'
import { DeleteOutlined, PlusOutlined, SearchOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { useScreen, useScreenerFields } from '../../api/hooks'
import type { ScreenConditionIn, ScreenIn, ScreenItem } from '../../api/types'
import { colorOf, errText, formatPct } from '../../utils/format'

// ---------------- 条件行模型 ----------------

type OpType = '>' | '>=' | '<' | '<=' | 'between'

interface CondRow {
  id: number
  field: string
  op: OpType
  /** value = 与常数比较；ref = 与另一字段比较（between 强制 value） */
  mode: 'value' | 'ref'
  value: number | null
  /** between 的上限；单值条件忽略 */
  value2: number | null
  ref: string
}

let rowSeq = 100
const nextId = () => ++rowSeq

const DEFAULT_ROWS: CondRow[] = [
  { id: 1, field: 'close', op: '>', mode: 'ref', value: null, value2: null, ref: 'ma20' },
  { id: 2, field: 'rsi14', op: '<', mode: 'value', value: 70, value2: null, ref: '' },
]

interface Preset {
  name: string
  desc: string
  order: { field: string; desc: boolean }
  build: () => Array<Partial<CondRow>>
}

const PRESETS: Preset[] = [
  {
    name: '均线多头',
    desc: '收盘>MA20 且 MA20>MA60',
    order: { field: 'pct_chg', desc: true },
    build: () => [
      { field: 'close', op: '>', mode: 'ref', ref: 'ma20' },
      { field: 'ma20', op: '>', mode: 'ref', ref: 'ma60' },
    ],
  },
  {
    name: '放量上攻',
    desc: '量比>1.5 且 涨跌幅>0',
    order: { field: 'volume_ratio', desc: true },
    build: () => [
      { field: 'volume_ratio', op: '>', mode: 'value', value: 1.5 },
      { field: 'pct_chg', op: '>', mode: 'value', value: 0 },
    ],
  },
  {
    name: '超跌区',
    desc: 'RSI14 < 30，按 RSI 升序',
    order: { field: 'rsi14', desc: false },
    build: () => [{ field: 'rsi14', op: '<', mode: 'value', value: 30 }],
  },
]

/** 大数字 → 亿/万 缩写 */
function fmtBig(v: number): string {
  if (Math.abs(v) >= 1e8) return `${(v / 1e8).toFixed(2)} 亿`
  if (Math.abs(v) >= 1e4) return `${(v / 1e4).toFixed(1)} 万`
  return v.toFixed(0)
}

/** 按字段单位格式化指标值（ret/volatility 为小数 → 百分比） */
function fmtField(v: number | null | undefined, unit: string): string {
  if (v == null) return '-'
  if (unit === '小数') return `${(v * 100).toFixed(2)}%`
  if (unit === '股') return fmtBig(v)
  if (unit === '元') return Math.abs(v) >= 1e4 ? fmtBig(v) : v.toFixed(2)
  if (unit === '') return v.toFixed(1)
  return v.toFixed(2)
}

function buildPayload(
  rows: CondRow[],
  orderField: string,
  orderDesc: boolean,
  limit: number,
): ScreenIn {
  const conditions: ScreenConditionIn[] = rows.map((r) => {
    if (r.op === 'between') {
      return { field: r.field, op: r.op, value: [r.value ?? 0, r.value2 ?? 0] }
    }
    if (r.mode === 'ref') return { field: r.field, op: r.op, ref: r.ref }
    return { field: r.field, op: r.op, value: r.value ?? 0 }
  })
  return { conditions, order_by: [{ field: orderField, desc: orderDesc }], limit }
}

/** 固定展示列（其余条件字段进 values 动态列） */
const FIXED_COLS = new Set(['close', 'pct_chg', 'turnover', 'amount'])

export default function Screener() {
  const navigate = useNavigate()
  const fieldsQuery = useScreenerFields()
  const screen = useScreen()

  const [rows, setRows] = useState<CondRow[]>(DEFAULT_ROWS)
  const [orderField, setOrderField] = useState('pct_chg')
  const [orderDesc, setOrderDesc] = useState(true)
  const [limit, setLimit] = useState(50)
  const [hint, setHint] = useState<string | null>(null)

  const fieldsData = fieldsQuery.data
  const catalog = fieldsData?.fields ?? []

  const cnOf = useMemo(
    () => Object.fromEntries(catalog.map((f) => [f.name, f.cn])) as Record<string, string>,
    [catalog],
  )
  const unitOf = useMemo(
    () => Object.fromEntries(catalog.map((f) => [f.name, f.unit])) as Record<string, string>,
    [catalog],
  )

  /** 分组字段选项（原始行情 / 技术指标） */
  const groupedFieldOptions = useMemo(() => {
    const toOption = (f: { name: string; cn: string; unit: string }) => ({
      value: f.name,
      label: `${f.cn}（${f.name}${f.unit ? `，${f.unit}` : ''}）`,
    })
    return [
      { label: '原始行情', options: catalog.filter((f) => f.kind === 'raw').map(toOption) },
      { label: '技术指标', options: catalog.filter((f) => f.kind === 'indicator').map(toOption) },
    ]
  }, [catalog])

  const flatFieldOptions = useMemo(() => catalog.map((f) => ({
    value: f.name,
    label: `${f.cn}（${f.name}）`,
  })), [catalog])

  const opOptions = useMemo(
    () => (fieldsData?.ops ?? [
      { op: '>', cn: '大于' }, { op: '>=', cn: '大于等于' },
      { op: '<', cn: '小于' }, { op: '<=', cn: '小于等于' },
      { op: 'between', cn: '介于' },
    ]).map((o) => ({ value: o.op, label: `${o.cn} ${o.op}` })),
    [fieldsData],
  )

  // ---------------- 条件行操作 ----------------

  const patchRow = (id: number, patch: Partial<CondRow>) =>
    setRows((prev) => prev.map((r) => (r.id === id ? { ...r, ...patch } : r)))

  const addRow = () =>
    setRows((prev) => [...prev, {
      id: nextId(), field: 'close', op: '>', mode: 'value', value: null, value2: null, ref: '',
    }])

  const removeRow = (id: number) =>
    setRows((prev) => (prev.length > 1 ? prev.filter((r) => r.id !== id) : prev))

  const applyPreset = (p: Preset) => {
    setRows(p.build().map((x) => ({
      id: nextId(), field: 'close', op: '>' as OpType, mode: 'value' as const,
      value: null, value2: null, ref: '', ...x,
    })))
    setOrderField(p.order.field)
    setOrderDesc(p.order.desc)
    setHint(null)
  }

  // ---------------- 提交 ----------------

  const validate = (): string | null => {
    if (rows.length === 0) return '至少添加一个筛选条件'
    for (const r of rows) {
      const cn = cnOf[r.field] ?? r.field
      if (r.op === 'between') {
        if (r.value == null || r.value2 == null) return `「${cn}」缺少区间边界`
        if (r.value > r.value2) return `「${cn}」区间下限大于上限`
      } else if (r.mode === 'ref') {
        if (!r.ref) return `「${cn}」未选择比较字段`
      } else if (r.value == null) {
        return `「${cn}」未填写比较数值`
      }
    }
    return null
  }

  const handleSubmit = () => {
    const err = validate()
    setHint(err)
    if (err) return
    screen.mutate(buildPayload(rows, orderField, orderDesc, limit))
  }

  // ---------------- 结果表格 ----------------

  const detailCols = useMemo(() => {
    const data = screen.data
    if (!data) return [] as string[]
    const set = new Set<string>()
    for (const c of data.conditions) {
      if (!FIXED_COLS.has(c.field)) set.add(c.field)
      if (c.ref && !FIXED_COLS.has(c.ref)) set.add(c.ref)
    }
    return [...set]
  }, [screen.data])

  const columns = useMemo<TableColumnsType<ScreenItem>>(() => {
    const cols: TableColumnsType<ScreenItem> = [
      { title: '#', key: 'idx', width: 56, render: (_v, _r, i) => i + 1 },
      { title: '代码', dataIndex: 'code', width: 90 },
      { title: '名称', dataIndex: 'name', width: 110 },
      {
        title: '收盘', dataIndex: 'close', width: 90, align: 'right',
        render: (v: number | null) => (v == null ? '-' : v.toFixed(2)),
      },
      {
        title: '涨跌幅', dataIndex: 'pct_chg', width: 92, align: 'right',
        render: (v: number | null) => (
          <span style={{ color: colorOf(v) }}>{formatPct(v)}</span>
        ),
      },
      {
        title: '换手率', dataIndex: 'turnover', width: 90, align: 'right',
        render: (v: number | null) => (v == null ? '-' : `${v.toFixed(2)}%`),
      },
      {
        title: '成交额', dataIndex: 'amount', width: 100, align: 'right',
        render: (v: number | null) => (v == null ? '-' : fmtBig(v)),
      },
    ]
    for (const f of detailCols) {
      cols.push({
        title: `${cnOf[f] ?? f}${unitOf[f] ? `(${unitOf[f]})` : ''}`,
        key: f,
        align: 'right',
        render: (_v, record) => fmtField(record.values[f], unitOf[f] ?? ''),
      })
    }
    return cols
  }, [detailCols, cnOf, unitOf])

  const result = screen.data

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* 条件编辑区 */}
      <Card size="small" title="筛选条件">
        <Space direction="vertical" size="middle" style={{ width: '100%' }}>
          <Space wrap size={[8, 8]}>
            <Typography.Text type="secondary">预设：</Typography.Text>
            {PRESETS.map((p) => (
              <Button key={p.name} size="small" onClick={() => applyPreset(p)}>
                {p.name}
              </Button>
            ))}
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {fieldsData?.note}
            </Typography.Text>
          </Space>

          {rows.map((r) => (
            <Space key={r.id} wrap size={[8, 8]} align="center">
              <Select
                style={{ width: 240 }}
                value={r.field}
                options={groupedFieldOptions}
                loading={fieldsQuery.isLoading}
                showSearch
                optionFilterProp="label"
                onChange={(v) => patchRow(r.id, { field: v })}
              />
              <Select
                style={{ width: 118 }}
                value={r.op}
                options={opOptions}
                onChange={(v: OpType) =>
                  patchRow(r.id, { op: v, mode: v === 'between' ? 'value' : r.mode })
                }
              />
              <Segmented
                size="small"
                options={[
                  { label: '数值', value: 'value' },
                  { label: '字段', value: 'ref' },
                ]}
                value={r.mode}
                disabled={r.op === 'between'}
                onChange={(v) => patchRow(r.id, { mode: v as 'value' | 'ref' })}
              />
              {r.op === 'between' ? (
                <>
                  <InputNumber
                    style={{ width: 130 }}
                    placeholder="下限"
                    value={r.value}
                    onChange={(v) => patchRow(r.id, { value: v })}
                  />
                  <Typography.Text type="secondary">~</Typography.Text>
                  <InputNumber
                    style={{ width: 130 }}
                    placeholder="上限"
                    value={r.value2}
                    onChange={(v) => patchRow(r.id, { value2: v })}
                  />
                </>
              ) : r.mode === 'ref' ? (
                <Select
                  style={{ width: 240 }}
                  placeholder="比较字段"
                  value={r.ref || undefined}
                  options={flatFieldOptions}
                  showSearch
                  optionFilterProp="label"
                  onChange={(v) => patchRow(r.id, { ref: v })}
                />
              ) : (
                <InputNumber
                  style={{ width: 160 }}
                  placeholder={`数值${unitOf[r.field] ? `（${unitOf[r.field]}）` : ''}`}
                  value={r.value}
                  onChange={(v) => patchRow(r.id, { value: v })}
                />
              )}
              <Button
                type="text"
                danger
                icon={<DeleteOutlined />}
                disabled={rows.length <= 1}
                onClick={() => removeRow(r.id)}
              />
            </Space>
          ))}

          <Space wrap size={[8, 8]}>
            <Button size="small" icon={<PlusOutlined />} onClick={addRow}>
              添加条件
            </Button>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              条件之间为 AND（同时满足）
            </Typography.Text>
          </Space>

          <Divider style={{ margin: '4px 0' }} />

          <Space wrap size={[12, 8]} align="center">
            <Space size={4}>
              <Typography.Text type="secondary">排序</Typography.Text>
              <Select
                style={{ width: 200 }}
                value={orderField}
                options={flatFieldOptions}
                showSearch
                optionFilterProp="label"
                onChange={setOrderField}
              />
              <Segmented
                size="small"
                options={[
                  { label: '降序', value: 'desc' },
                  { label: '升序', value: 'asc' },
                ]}
                value={orderDesc ? 'desc' : 'asc'}
                onChange={(v) => setOrderDesc(v === 'desc')}
              />
            </Space>
            <Space size={4}>
              <Typography.Text type="secondary">条数</Typography.Text>
              <InputNumber
                style={{ width: 90 }}
                min={1}
                max={fieldsData?.max_limit ?? 200}
                value={limit}
                onChange={(v) => setLimit(v ?? 50)}
              />
            </Space>
            <Button
              type="primary"
              icon={<SearchOutlined />}
              loading={screen.isPending}
              onClick={handleSubmit}
            >
              开始筛选
            </Button>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              全市场首次计算约 10~15 秒，之后命中服务端缓存秒回
            </Typography.Text>
          </Space>

          {hint && <Alert type="warning" showIcon message={hint} />}
          {fieldsQuery.isError && (
            <Alert
              type="error"
              showIcon
              message="字段目录加载失败"
              description={errText(fieldsQuery.error)}
            />
          )}
          {screen.isError && (
            <Alert
              type="error"
              showIcon
              message="筛选执行失败"
              description={errText(screen.error)}
            />
          )}
        </Space>
      </Card>

      {/* 结果区 */}
      <Card size="small" title="筛选结果">
        {!result && !screen.isPending && (
          <Empty description="配置条件后点击「开始筛选」" />
        )}
        {screen.isPending && (
          <div style={{ padding: 32, textAlign: 'center' }}>
            <Typography.Text type="secondary">
              正在全市场筛选（首次约 10~15 秒）…
            </Typography.Text>
          </div>
        )}
        {result && (
          <Space direction="vertical" size="middle" style={{ width: '100%' }}>
            <Space wrap size={[8, 8]}>
              <Tag color="blue">最新交易日 {result.latest_date}</Tag>
              <Tag>全市场 {result.universe}</Tag>
              <Tag>原始条件后 {result.after_raw_filter}</Tag>
              <Tag color="green">命中 {result.total}</Tag>
              <Tag>跳过（数据不足）{result.skipped}</Tag>
              <Tag>{result.elapsed_ms} ms{result.cached ? '（缓存）' : ''}</Tag>
            </Space>
            <Table<ScreenItem>
              rowKey="code"
              size="small"
              columns={columns}
              dataSource={result.items}
              pagination={{ pageSize: 20, showSizeChanger: false, showTotal: (t) => `共 ${t} 条` }}
              scroll={{ x: 'max-content' }}
              onRow={(record) => ({
                onClick: () => navigate(`/stocks?code=${record.code}`),
                style: { cursor: 'pointer' },
              })}
            />
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              点击任意行可跳转个股行情页查看 K 线；红涨绿跌，指标单位见列名括号。
            </Typography.Text>
          </Space>
        )}
      </Card>
    </div>
  )
}
