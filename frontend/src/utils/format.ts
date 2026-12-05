/**
 * 通用格式化与配色常量 —— 红涨绿跌口径全局统一。
 */
export const UP = '#ef232a'
export const DOWN = '#14b143'

/** 按数值正负取涨跌色（null 视为平盘） */
export const colorOf = (v: number | null | undefined): string =>
  (v ?? 0) >= 0 ? UP : DOWN

/** 字节数 → 人类可读（MB/GB） */
export function formatBytes(bytes: number): string {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} GB`
  return `${(bytes / 1024 ** 2).toFixed(1)} MB`
}

/** 百分比展示：可选带正号 */
export function formatPct(v: number | null | undefined, withSign = true): string {
  if (v == null) return '-'
  return `${withSign && v > 0 ? '+' : ''}${v.toFixed(2)}%`
}

/** 大数字 → 亿/万 缩写（成交额/资金等） */
export function formatBig(v: number | null | undefined): string {
  if (v == null) return '-'
  if (Math.abs(v) >= 1e8) return `${(v / 1e8).toFixed(2)} 亿`
  if (Math.abs(v) >= 1e4) return `${(v / 1e4).toFixed(1)} 万`
  return v.toFixed(0)
}

/** 从 axios 错误中提取后端 detail 或本地 message */
export function errText(error: unknown): string {
  const e = error as {
    response?: { data?: { detail?: string } }
    message?: string
  }
  return e?.response?.data?.detail ?? e?.message ?? '未知错误'
}
