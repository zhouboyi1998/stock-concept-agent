/**
 * AI 问答页（S2-D）—— 数据源：
 *   POST /api/chat   单轮 Plan-and-Execute（LLM 规划 → 调工具 → 生成简报）
 *
 * 交互：输入问题（Ctrl+Enter 发送）→ 等待 Agent → Markdown 简报 + 工具轨迹折叠。
 * 注意：S2 为单轮问答，每次提问独立、不保留上下文（多轮在 S3 规划）。
 */
import { useState } from 'react'
import type { KeyboardEvent } from 'react'
import {
  Alert,
  Button,
  Card,
  Collapse,
  Divider,
  Empty,
  Input,
  Space,
  Spin,
  Tag,
  Typography,
} from 'antd'
import {
  CheckCircleTwoTone,
  ClockCircleOutlined,
  CloseCircleTwoTone,
  RobotOutlined,
  SendOutlined,
} from '@ant-design/icons'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { useChat } from '../../api/hooks'
import type { ToolTrace } from '../../api/types'
import { errText } from '../../utils/format'

const EXAMPLES = [
  '贵州茅台近一年走势如何？请给出关键数据',
  '今天市场整体涨跌情况怎么样？',
  '筛选收盘价站上 60 日均线、换手率大于 2% 的股票',
  '对 600519 做 5/20 双均线回测，初始资金 100 万',
]

/** 503 判定：未配置 LLM Key（后端 detail 已含配置指引） */
const is503 = (error: unknown): boolean =>
  (error as { response?: { status?: number } })?.response?.status === 503

/** 单步轨迹：状态图标 + 工具名 + 摘要 + 耗时 + 参数 JSON */
function TracePanel({ trace }: { trace: ToolTrace }) {
  return (
    <Card size="small" style={{ background: '#fafafa' }}>
      <Space direction="vertical" size={6} style={{ width: '100%' }}>
        <Space wrap size={8}>
          {trace.ok ? (
            <CheckCircleTwoTone twoToneColor="#52c41a" />
          ) : (
            <CloseCircleTwoTone twoToneColor="#ff4d4f" />
          )}
          <Tag color="blue">
            {trace.step}. {trace.tool}
          </Tag>
          <Typography.Text>{trace.brief}</Typography.Text>
          <Typography.Text type="secondary">{trace.elapsed_ms} ms</Typography.Text>
        </Space>
        <pre
          style={{
            margin: 0,
            fontSize: 12,
            color: '#595959',
            whiteSpace: 'pre-wrap',
            wordBreak: 'break-all',
          }}
        >
          {JSON.stringify(trace.args, null, 2)}
        </pre>
      </Space>
    </Card>
  )
}

export default function Chat() {
  const [question, setQuestion] = useState('')
  const chat = useChat()
  const result = chat.data
  const pending = chat.isPending

  const ask = (text?: string) => {
    const q = (text ?? question).trim()
    if (!q || pending) return
    setQuestion(q)
    chat.mutate({ question: q })
  }

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
      e.preventDefault()
      ask()
    }
  }

  const clear = () => {
    setQuestion('')
    chat.reset()
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* 提问区 */}
      <Card
        size="small"
        title={
          <Space>
            <RobotOutlined />
            <span>向 Agent 提问</span>
          </Space>
        }
        extra={<Tag color="purple">单轮问答 · 数据来自本地行情库</Tag>}
      >
        <Space direction="vertical" size="middle" style={{ width: '100%' }}>
          <Input.TextArea
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder="例如：贵州茅台近一年走势如何？ / 今天市场怎么样？ / 筛选站上 60 日线的股票 / 对 600519 做双均线回测"
            autoSize={{ minRows: 3, maxRows: 6 }}
            maxLength={500}
            showCount
            disabled={pending}
          />
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: 12,
              flexWrap: 'wrap',
            }}
          >
            <Space wrap size={[8, 8]}>
              <Typography.Text type="secondary">试试：</Typography.Text>
              {EXAMPLES.map((ex) => (
                <Tag
                  key={ex}
                  style={{ cursor: pending ? 'not-allowed' : 'pointer' }}
                  onClick={() => {
                    if (!pending) ask(ex)
                  }}
                >
                  {ex}
                </Tag>
              ))}
            </Space>
            <Space>
              <Button onClick={clear} disabled={pending || (!question && !result && !chat.isError)}>
                清空
              </Button>
              <Button
                type="primary"
                icon={<SendOutlined />}
                loading={pending}
                disabled={!question.trim()}
                onClick={() => ask()}
              >
                发送
              </Button>
            </Space>
          </div>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            Ctrl + Enter 发送；Agent 会自动规划工具调用（行情 / 指标 / 筛选 / 回测 / 市场概览），
            数字均来自本地数据，口径为不复权日线。
          </Typography.Text>
        </Space>
      </Card>

      {/* 错误提示（503 额外给出配置引导） */}
      {chat.isError && (
        <Alert
          type="error"
          showIcon
          message={is503(chat.error) ? 'LLM 未配置（503）' : '问答失败'}
          description={
            <Space direction="vertical" size={2}>
              <span>{errText(chat.error)}</span>
              {is503(chat.error) && (
                <Typography.Text type="secondary">
                  在 backend/.env 中填写 AGENT_LLM_API_KEY（参考 backend/.env.example），保存后重启后端。
                </Typography.Text>
              )}
            </Space>
          }
        />
      )}

      {/* 等待中 */}
      {pending && (
        <Card size="small">
          <Space
            direction="vertical"
            align="center"
            size={12}
            style={{ width: '100%', padding: '28px 0' }}
          >
            <Spin size="large" />
            <Typography.Text type="secondary">
              Agent 正在规划并调用工具，通常需要 5~20 秒…
            </Typography.Text>
          </Space>
        </Card>
      )}

      {/* 结果：Markdown 简报 + 轨迹折叠 */}
      {!pending && result && (
        <Card
          size="small"
          title={
            <Space>
              <RobotOutlined />
              <span>分析简报</span>
            </Space>
          }
          extra={
            <Space wrap size={[6, 6]}>
              {result.model && <Tag color="geekblue">{result.model}</Tag>}
              <Tag icon={<ClockCircleOutlined />}>{result.elapsed_ms} ms</Tag>
              <Tag color={result.tool_trace.length ? 'blue' : 'default'}>
                {result.tool_trace.length} 步工具
              </Tag>
            </Space>
          }
        >
          <div className="md-body">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{result.answer}</ReactMarkdown>
          </div>
          {result.data_quality && (
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              数据口径：{result.data_quality}
            </Typography.Text>
          )}
          <Divider style={{ margin: '12px 0' }} />
          <Collapse
            size="small"
            items={[
              {
                key: 'trace',
                label: `工具调用轨迹（${result.tool_trace.length} 步）`,
                children: result.tool_trace.length ? (
                  <Space direction="vertical" size={8} style={{ width: '100%' }}>
                    {result.tool_trace.map((t) => (
                      <TracePanel key={t.step} trace={t} />
                    ))}
                  </Space>
                ) : (
                  <Typography.Text type="secondary">本轮未调用工具（纯对话回答）。</Typography.Text>
                ),
              },
            ]}
          />
        </Card>
      )}

      {/* 初始空态 */}
      {!pending && !result && !chat.isError && (
        <Empty
          image={Empty.PRESENTED_IMAGE_SIMPLE}
          description="输入问题后，Agent 会规划工具调用并给出带数据时点的回答"
        />
      )}
    </div>
  )
}
