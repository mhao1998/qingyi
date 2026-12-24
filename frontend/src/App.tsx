import {
  ApiOutlined,
  BarChartOutlined,
  BellOutlined,
  BookOutlined,
  DeploymentUnitOutlined,
  EditOutlined,
  FileImageOutlined,
  GlobalOutlined,
  MonitorOutlined,
  PictureOutlined,
  SafetyCertificateOutlined,
  SearchOutlined,
  ShopOutlined,
  UnorderedListOutlined,
} from '@ant-design/icons';
import { App as AntdApp, Spin, Dropdown } from 'antd';
import type { ReactNode } from 'react';
import { Link, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import ProductBar from './ProductBar';
import ErrorBoundary from './ErrorBoundary';
import { ProductProvider } from './product-context';
import { AuthProvider, ROLE_LABEL, useAuth } from './auth';
import AgentsPage from './ops/AgentsPage';
import AmazonPage from './ops/AmazonPage';
import ContentPage from './ops/ContentPage';
import MaterialsPage from './ops/MaterialsPage';
import McpPage from './ops/McpPage';
import MarketPage from './ops/MarketPage';
import QualificationPage from './ops/QualificationPage';
import RulesPage from './ops/RulesPage';
import CreatorPage from './ops/CreatorPage';
import SelectionPage from './ops/SelectionPage';
import EvalPage from './pages/EvalPage';
import LoginPage from './pages/LoginPage';
import OnlinePage from './pages/OnlinePage';
import TaskDetailPage from './pages/TaskDetailPage';
import TaskListPage from './pages/TaskListPage';

type NavItem = {
  key: string;
  label: string;
  hint: string;
  icon: ReactNode;
  badge?: string;
};

const NAV_GROUPS: { label: string; items: NavItem[] }[] = [
  {
    label: '任务',
    items: [
      { key: '/tasks', label: '商品任务', hint: '全流程任务与人工确认', icon: <UnorderedListOutlined /> },
    ],
  },
  {
    label: '选品',
    items: [
      { key: '/selection', label: '选品采集', hint: '多站点候选采集与管理', icon: <SearchOutlined /> },
      { key: '/creators', label: '达人营销', hint: 'TikTok 智能匹配与建联', icon: <GlobalOutlined /> },
      { key: '/market', label: '市场洞察', hint: '市场规模与趋势洞察', icon: <GlobalOutlined /> },
      { key: '/qualification', label: '合格判定', hint: '准入与合规校验', icon: <SafetyCertificateOutlined /> },
    ],
  },
  {
    label: '上架',
    items: [
      { key: '/content', label: '内容创作', hint: 'Listing 文案 / Claims / Lint', icon: <EditOutlined /> },
      {
        key: '/materials/task',
        label: '任务素材',
        hint: '按任务 need 匹配与确认',
        icon: <FileImageOutlined />,
      },
      { key: '/materials', label: '素材库', hint: '素材检索与匹配', icon: <PictureOutlined /> },
      { key: '/amazon', label: 'Amazon 上架', hint: 'Listing / 合规 / 广告', icon: <ShopOutlined /> },
    ],
  },
  {
    label: '复盘',
    items: [
      { key: '/eval', label: '评测与诊断', hint: '检索 / 评论 / 广告', icon: <BarChartOutlined /> },
    ],
  },
  {
    label: '系统',
    items: [
      { key: '/rules', label: '规则库', hint: '平台规则与版本', icon: <BookOutlined /> },
      { key: '/agents', label: 'Agent 编排', hint: '编排与路由调试', icon: <DeploymentUnitOutlined /> },
      {
        key: '/mcp',
        label: 'MCP 工具台',
        hint: '工具目录与 Scope',
        icon: <ApiOutlined />,
      },
      {
        key: '/online',
        label: '线上监控',
        hint: '延迟 / 错误率 / bad case',
        icon: <MonitorOutlined />,
      },
    ],
  },
];

const PAGE_NAME: Record<string, string> = {
  '/amazon': 'Amazon 上架',
  '/tasks': '商品任务',
  '/creators': '达人营销',
  '/selection': '选品采集',
  '/market': '市场洞察',
  '/content': '内容创作',
  '/materials/task': '任务素材',
  '/materials': '素材库',
  '/mcp': 'MCP 工具台',
  '/qualification': '合格判定',
  '/rules': '规则库',
  '/agents': 'Agent 编排',
  '/eval': '评测与诊断',
  '/online': '线上监控',
};

function NavList({ items, activeKey }: { items: NavItem[]; activeKey: string }) {
  return (
    <>
      {items.map((item) => (
        <Link
          className={`nav-item ${activeKey === item.key ? 'is-active' : ''}`}
          key={item.key}
          to={item.key}
        >
          <span className="nav-icon">{item.icon}</span>
          <span className="nav-text">
            <strong>{item.label}</strong>
            <small>{item.hint}</small>
          </span>
        </Link>
      ))}
    </>
  );
}

function Shell() {
  const { message } = AntdApp.useApp();
  const location = useLocation();
  const { user, checking, logout } = useAuth();
  const activeKey = ['/tasks', '/creators', '/selection', '/market', '/qualification', '/amazon', '/eval', '/materials/task', '/materials', '/mcp', '/online', '/rules', '/agents', '/content']
    .find((key) => location.pathname.startsWith(key)) || '/tasks';
  const pageName = location.pathname.startsWith('/tasks/')
    ? '任务详情'
    : PAGE_NAME[activeKey] || '商品任务';

  if (checking) {
    return (
      <div className="login-stage">
        {/* 单独使用的 Spin 不支持 tip，会打 antd 告警；文案放在外面 */}
        <Spin size="large" />
        <p style={{ marginTop: 12, color: '#8a948e', fontSize: 12 }}>正在校验登录状态…</p>
      </div>
    );
  }

  if (!user) {
    return <LoginPage />;
  }

  return (
    <ProductProvider>
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">Q</span>
          <span className="brand-text">
            <strong>qingyi</strong>
            <span>CROSS-BORDER OPS</span>
          </span>
        </div>

        {NAV_GROUPS.map((group) => (
          <nav className="nav-group" key={group.label}>
            <div className="nav-label">{group.label}</div>
            <NavList items={group.items} activeKey={activeKey} />
          </nav>
        ))}

        <div className="sidebar-foot">
          <div className="source-card">
            <div className="source-top">
              <span className="source-dot" />
              FastAPI · SQLite
            </div>
            <small>任务 / Gate / 证据链已接后端</small>
            <button
              type="button"
              onClick={() => window.open('http://127.0.0.1:8010/docs', '_blank', 'noopener')}
            >
              查看接口文档 →
            </button>
          </div>
          <div className="sidebar-version">qingyi · REACT v0.5</div>
        </div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <div className="crumb">
            qingyi <span className="crumb-sep">/</span> 工作台 <span className="crumb-sep">/</span>{' '}
            <strong>{pageName}</strong>
          </div>
          <div className="topbar-right">
            <span className="status-pill">
              <span className="dot" />
              FastAPI · 8010
            </span>
            <button
              className="icon-btn"
              type="button"
              title="通知"
              onClick={() => message.info('暂无新通知；任务与证据链状态以列表为准')}
            >
              <BellOutlined />
            </button>
            <span className="avatar" title={`${user.display_name} · ${ROLE_LABEL[user.role] || user.role}`}>
              {user.display_name.slice(0, 1)}
            </span>
            <Dropdown
              menu={{
                items: [
                  { key: 'who', label: `${user.display_name} · ${ROLE_LABEL[user.role] || user.role}`, disabled: true },
                  { type: 'divider' },
                  { key: 'logout', label: '退出登录' },
                ],
                onClick: ({ key }) => {
                  if (key === 'logout') void logout();
                },
              }}
              trigger={['click']}
            >
              <button className="icon-btn" type="button" title="账号">
                {user.username}
              </button>
            </Dropdown>
          </div>
        </header>

        <ProductBar />

        <main className="content">
          <ErrorBoundary resetKey={location.pathname}>
            <Routes>
            <Route path="/amazon" element={<AmazonPage />} />
            <Route path="/tasks" element={<TaskListPage />} />
            <Route path="/tasks/:taskId" element={<TaskDetailPage />} />
            <Route path="/creators" element={<CreatorPage />} />
            <Route path="/selection" element={<SelectionPage />} />
            <Route path="/market" element={<MarketPage />} />
            <Route path="/content" element={<ContentPage />} />
            <Route path="/materials" element={<MaterialsPage />} />
            <Route path="/materials/task" element={<MaterialsPage mode="task" />} />
            <Route path="/mcp" element={<McpPage />} />
            <Route path="/online" element={<OnlinePage />} />
            <Route path="/cn-pet" element={<Navigate to="/selection" replace />} />
            <Route path="/qualification" element={<QualificationPage />} />
            <Route path="/rules" element={<RulesPage />} />
            <Route path="/agents" element={<AgentsPage />} />
            <Route path="/eval" element={<EvalPage />} />
            <Route path="*" element={<Navigate to="/tasks" replace />} />
          </Routes>
          </ErrorBoundary>
        </main>
      </div>
    </ProductProvider>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <Shell />
    </AuthProvider>
  );
}
