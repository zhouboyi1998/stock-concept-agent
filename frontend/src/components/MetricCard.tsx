/**
 * 指标卡 —— antd Statistic 的轻量封装，支持数值着色与后缀。
 */
import { Card, Statistic, Typography } from 'antd'
import type { ReactNode } from 'react'

interface Props {
  title: string
  value: ReactNode
  suffix?: ReactNode
  precision?: number
  valueColor?: string
  hint?: string
  loading?: boolean
}

export default function MetricCard({
  title,
  value,
  suffix,
  precision,
  valueColor,
  hint,
  loading = false,
}: Props) {
  return (
    <Card size="small" loading={loading}>
      <Statistic
        title={title}
        value={value as string | number}
        precision={precision}
        suffix={suffix}
        valueStyle={valueColor ? { color: valueColor } : undefined}
      />
      {hint ? (
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          {hint}
        </Typography.Text>
      ) : null}
    </Card>
  )
}
