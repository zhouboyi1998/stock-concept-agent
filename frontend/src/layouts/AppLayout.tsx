/**
 * 全局布局 —— 左侧导航 + 顶栏 + 内容区。
 * 导航分组按 PLAN 终态信息架构组织：数据组（V0）+ 分析组（S1）+ 智能组（S2）。
 */
import {
  DatabaseOutlined,
  FilterOutlined,
  FundOutlined,
  LineChartOutlined,
  PieChartOutlined,
  RobotOutlined,
} from '@ant-design/icons'
import { Layout, Menu, Space, Tag, Typography } from 'antd'
import type { MenuProps } from 'antd'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useHealth } from '../api/hooks'

const { Content, Header, Sider } = Layout

const MENU_ITEMS: MenuProps['items'] = [
  {
    type: 'group',
    label: '数据',
    children: [
      { key: '/', icon: <PieChartOutlined />, label: '市场概览' },
      { key: '/stocks', icon: <LineChartOutlined />, label: '个股行情' },
      { key: '/data-health', icon: <DatabaseOutlined />, label: '数据体检' },
    ],
  },
  {
    type: 'group',
    label: '分析',
    children: [
      { key: '/screener', icon: <FilterOutlined />, label: '选股筛选' },
      { key: '/backtest', icon: <FundOutlined />, label: '策略回测' },
    ],
  },
  {
    type: 'group',
    label: '智能',
    children: [{ key: '/chat', icon: <RobotOutlined />, label: 'AI 问答' }],
  },
]

const PAGE_TITLES: Record<string, string> = {
  '/': '市场概览',
  '/stocks': '个股行情',
  '/screener': '选股筛选',
  '/backtest': '策略回测',
  '/chat': 'AI 问答',
  '/data-health': '数据体检',
}

export default function AppLayout() {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const { isSuccess } = useHealth()

  // 兼容未来 /stocks/600519 之类的子路径
  const section = '/' + (pathname.split('/')[1] ?? '')
  const selectedKey = section === '/' ? '/' : section
  const title = PAGE_TITLES[selectedKey] ?? '市场概览'

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider theme="dark" width={200}>
        <div
          style={{
            height: 56,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            color: '#fff',
            fontSize: 16,
            fontWeight: 600,
            letterSpacing: 1,
          }}
        >
          Stock Agent
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[selectedKey]}
          items={MENU_ITEMS}
          onClick={({ key }) => navigate(key)}
        />
      </Sider>
      <Layout>
        <Header
          style={{
            background: '#fff',
            padding: '0 24px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
          }}
        >
          <Typography.Text strong style={{ fontSize: 16 }}>
            {title}
          </Typography.Text>
          <Space size="middle">
            <Tag color="blue">数据口径：不复权日线</Tag>
            <Tag color={isSuccess ? 'success' : 'error'}>
              {isSuccess ? 'API 正常' : 'API 连接中…'}
            </Tag>
          </Space>
        </Header>
        <Content style={{ padding: 16 }}>
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  )
}
