import {
  FileTextOutlined,
  PictureOutlined,
  SafetyCertificateOutlined,
  SearchOutlined,
} from '@ant-design/icons';
import {
  Alert,
  App,
  Button,
  Card,
  Checkbox,
  Col,
  Row,
  Select,
  Space,
  Table,
  Tag,
  Typography,
} from 'antd';
import { useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import { PageHead, StatGrid } from './ui';
import './ops.css';
import { errorText } from '../error-text';

const CORE_AGENTS = [
  'selection_insight',
  'listing_creation',
  'material_matching',
  'compliance_launch',
];

const AGENT_LABELS: Record<string, string> = {
  selection_insight: '选品洞察',
  listing_creation: 'Listing 创作',
  material_matching: '素材匹配',
  compliance_launch: '合规与上市',
  ops_diagnosis: '运营诊断',
};

const AGENT_ICONS: Record<string, ReactNode> = {
  selection_insight: <SearchOutlined />,
  listing_creation: <FileTextOutlined />,
  material_matching: <PictureOutlined />,
  compliance_launch: <SafetyCertificateOutlined />,
};

const AGENT_DESC: Record<string, string> = {
  selection_insight: '市场容量、竞品、评论与机会评分',
  listing_creation: '关键词、文案、Lint 与图片计划',
  material_matching: 'need 分析、混合召回、精排与兜底',
  compliance_launch: '规则、IP、语义审核与内容包',
};

const GATES = [
  { gate: 'G1', after: '选品洞察之后', content: '选题确认：机会卡、价格带、毛利' },
  { gate: 'G2', after: '产品方案之后', content: '方案确认：Brief、成本、定价' },
  { gate: 'G3', after: '素材匹配之后', content: '素材任务：素材落库且文件可读' },
  { gate: 'G4', after: '合规审核之后', content: '内容审核：批准 / 修改 / 知情忽略' },
];

const INPUT_LABELS: Record<string, string> = {
  product: '商品事实 / ProductBrief',
  keywords: '关键词库',
  materials: '素材库',
  rules: '平台规则包',
  draft: 'Listing 草稿',
};

const FALLBACK_INTENTS = [
  { key: 'selection', label: '选品分析', agent_label: '选品洞察' },
  { key: 'content', label: 'Listing 创作', agent_label: 'Listing 创作' },
  { key: 'material', label: '素材匹配', agent_label: '素材匹配' },
  { key: 'compliance', label: '合规审核', agent_label: '合规与上市' },
];

const CHAIN: Array<[string, string, string]> = [
  ['agent', '选品洞察', 'OpportunityCard'],
  ['gate', 'G1', '选题确认'],
  ['agent', '产品方案', 'ProductBrief'],
  ['gate', 'G2', '方案确认'],
  ['manual', '供应商打样', '线下 / 询价验样'],
  ['agent', 'Listing 创作', 'ListingDraft'],
  ['subgraph', '素材匹配 RAG 子图', 'RAG 子图'],
  ['gate', 'G3', '素材任务'],
  ['agent', '合规审核', 'ComplianceReport'],
  ['gate', 'G4', '内容审核'],
  ['agent', '内容包', '导出与归档'],
  ['manual', '测款复盘', '线下 / 复盘放量'],
];

export default function AgentsPage() {
  const { message } = App.useApp();
  const navigate = useNavigate();
  const [agentFilter, setAgentFilter] = useState('ALL');
  const [intent, setIntent] = useState('content');
  const [platform, setPlatform] = useState('amazon');
  const [checks, setChecks] = useState<Record<string, boolean>>({
    product: true,
    keywords: true,
    materials: true,
    rules: true,
    draft: true,
  });
  const [result, setResult] = useState<any>(null);
  const [routing, setRouting] = useState(false);
  const [skills, setSkills] = useState<any[]>([]);
  const [intents, setIntents] = useState<any[]>([]);
  const [platformTools, setPlatformTools] = useState<any[]>([]);
  const [searchQuery, setSearchQuery] = useState('查询竞品价格');
  const [searchResult, setSearchResult] = useState<any>(null);
  const [searching, setSearching] = useState(false);
  const [pendingTasks, setPendingTasks] = useState<any[]>([]);

  useEffect(() => {
    api.listTasks()
      .then((rows) => setPendingTasks(rows.filter((task) => task.status === 'WAITING_GATE')))
      .catch(() => setPendingTasks([]));
  }, []);

  useEffect(() => {
    api.getPlatformTools()
      .then((data) => setPlatformTools((data.tools || []).filter((tool: any) => tool.business)))
      .catch(() => setPlatformTools([]));
  }, []);

  useEffect(() => {
    api.getSkills()
      .then((data) => setSkills(data.skills || []))
      .catch(() => setSkills([]));
  }, []);

  useEffect(() => {
    api.getAgentIntents()
      .then((data) => {
        const rows = data.intents || [];
        setIntents(rows);
        if (rows.length) {
          setIntent((current) =>
            rows.some((row: any) => row.key === current) ? current : rows[0].key,
          );
        }
      })
      .catch(() => setIntents([]));
  }, []);

  const runToolSearch = async () => {
    setSearching(true);
    try {
      setSearchResult(await api.searchPlatformTools(searchQuery, 5));
    } finally {
      setSearching(false);
    }
  };

  const runRoute = async () => {
    setRouting(true);
    try {
      const inputs = Object.keys(checks).filter((key) => checks[key]);
      setResult(await api.routeAgent({ intent, platform, inputs }));
    } catch (error: any) {
      message.error(errorText(error, '路由失败'));
    } finally {
      setRouting(false);
    }
  };

  const agentCards = useMemo(() => {
    return CORE_AGENTS.map((key) => {
      const rows = skills.filter((skill) => skill.agent === key);
      return {
        key,
        total: rows.length,
        ready: rows.filter((skill) => skill.status === 'ready').length,
      };
    });
  }, [skills]);

  const readyCount = skills.filter((skill) => skill.status === 'ready').length;
  const rows = skills.filter((skill) => agentFilter === 'ALL' || skill.agent === agentFilter);
  const intentOptions = (intents.length ? intents : FALLBACK_INTENTS).map((item: any) => ({
    value: item.key,
    label: `${item.label} · ${item.agent_label}`,
  }));

  return (
    <div className="ops-page">
      <PageHead
        eyebrow="AGENT ORCHESTRATION"
        title="Agent 编排与 Skill 路由"
        sub="系统调度与调试视图：展示真实 Skill 注册表、人工 Gate 和服务端路由判定结果。"
      />

      <StatGrid
        items={[
          { label: '核心 Agent', value: agentCards.length, suffix: '个', meta: '选品 / 内容 / 素材 / 合规' },
          { label: '注册 Skill', value: skills.length, suffix: '个', meta: `${readyCount} ready / ${skills.length - readyCount} planned` },
          { label: '人工 Gate', value: GATES.length, suffix: '个', meta: 'G1 选题 / G2 方案 / G3 素材 / G4 内容' },
          { label: 'MCP 业务工具', value: platformTools.length, suffix: '个', meta: '来自 MCP 平台工具目录' },
        ]}
      />

      <Card
        title="人工确认点（HITL）"
        style={{ marginBottom: 14 }}
        extra={<Tag color={pendingTasks.length ? 'gold' : 'default'}>{pendingTasks.length} 个待确认</Tag>}
      >
        <Row gutter={16}>
          <Col xs={24} lg={12}>
            <Table
              size="small"
              rowKey="gate"
              pagination={false}
              dataSource={GATES}
              columns={[
                { title: 'Gate', dataIndex: 'gate', width: 60 },
                { title: '触发位置', dataIndex: 'after', width: 140 },
                { title: '你要确认什么', dataIndex: 'content' },
              ]}
            />
          </Col>
          <Col xs={24} lg={12}>
            <Typography.Text strong>当前等你确认的任务</Typography.Text>
            <div style={{ marginTop: 8 }}>
              {pendingTasks.length ? (
                pendingTasks.map((task) => (
                  <Button
                    key={task.id}
                    type="link"
                    style={{ paddingLeft: 0, display: 'block' }}
                    onClick={() => navigate(`/tasks/${task.id}`)}
                  >
                    {task.product_name || task.id} · {String(task.current_node || '').replace('gate_', '').toUpperCase()} · 去确认
                  </Button>
                ))
              ) : (
                <Typography.Text type="secondary">暂无；任务跑到 Gate 会停在这里等你。</Typography.Text>
              )}
            </div>
          </Col>
        </Row>
      </Card>

      <Card title="主链路" style={{ marginBottom: 14 }}>
        <div className="ops-flow">
          {CHAIN.map(([type, title, sub]) => (
            <div className={`ops-flow-node ${type}`} key={title}>
              <strong style={{ fontSize: 11.5 }}>{title}</strong>
              <div style={{ fontSize: 9.5, color: '#8a948e', marginTop: 2 }}>{sub}</div>
            </div>
          ))}
        </div>
      </Card>

      <Card
        title="Agent 与 Skill 注册表"
        extra={<Button size="small" onClick={() => setAgentFilter('ALL')}>查看全部</Button>}
        style={{ marginBottom: 14 }}
      >
        <Row gutter={10} style={{ marginBottom: 12 }}>
          {agentCards.map((agent) => (
            <Col xs={24} md={12} xl={6} key={agent.key}>
              <Card
                size="small"
                hoverable
                onClick={() => setAgentFilter(agentFilter === agent.key ? 'ALL' : agent.key)}
                style={{ borderColor: agentFilter === agent.key ? '#3c6b5c' : undefined }}
              >
                <Space>
                  <Tag color="green">{AGENT_ICONS[agent.key]}</Tag>
                  <strong>{AGENT_LABELS[agent.key]}</strong>
                </Space>
                <div style={{ marginTop: 6, fontSize: 11, color: '#8a948e' }}>
                  {AGENT_DESC[agent.key]}
                </div>
                <div className="ops-mono" style={{ marginTop: 6 }}>
                  {agent.ready}/{agent.total} skills ready
                </div>
              </Card>
            </Col>
          ))}
        </Row>
        <Table
          rowKey="name"
          size="small"
          pagination={false}
          scroll={{ y: 320 }}
          dataSource={rows}
          columns={[
            { title: 'Skill', dataIndex: 'name', width: 190, render: (value: string) => <span className="ops-mono">{value}</span> },
            { title: 'Agent', dataIndex: 'agent', width: 130, render: (value: string) => AGENT_LABELS[value] || value },
            { title: '状态', dataIndex: 'status', width: 90, render: (value: string) => <Tag color={value === 'ready' ? 'green' : 'gold'}>{value}</Tag> },
            { title: '输入', dataIndex: 'input', render: (value: string) => value || '—' },
            { title: '输出', dataIndex: 'output', render: (value: string) => value || '—' },
          ]}
        />
      </Card>

      <Card
        title="Skill 路由判定"
        extra={<Tag color="blue">服务端执行 · 写审计</Tag>}
        style={{ marginBottom: 14 }}
      >
        <Row gutter={16}>
          <Col xs={24} lg={8}>
            <Space direction="vertical" style={{ width: '100%' }}>
              <Select
                style={{ width: '100%' }}
                value={intent}
                onChange={setIntent}
                options={intentOptions}
              />
              <Select
                style={{ width: '100%' }}
                value={platform}
                onChange={setPlatform}
                options={[
                  { value: 'amazon', label: 'Amazon US' },
                  { value: 'shopee', label: 'Shopee SG' },
                  { value: 'tiktok_shop', label: 'TikTok Shop MY' },
                ]}
              />
              {Object.keys(INPUT_LABELS).map((key) => (
                <Checkbox
                  key={key}
                  checked={checks[key]}
                  onChange={(event) => setChecks({ ...checks, [key]: event.target.checked })}
                >
                  {INPUT_LABELS[key]}
                </Checkbox>
              ))}
              <Button type="primary" loading={routing} onClick={runRoute}>运行路由</Button>
            </Space>
          </Col>
          <Col xs={24} lg={16}>
            {!result ? (
              <Alert type="info" showIcon message="点击「运行路由」提交到服务端，返回 route_id 与判定依据" />
            ) : (
              <>
                <Alert
                  type={result.blocked ? 'error' : result.missing_soft?.length ? 'warning' : 'success'}
                  showIcon
                  message={
                    result.blocked
                      ? `硬阻断：缺少 ${result.missing_hard.join('、')}`
                      : result.missing_soft?.length
                        ? `可执行，已启用回退（${result.missing_soft.join('、')}）`
                        : '可直接执行'
                  }
                  description={`${result.route_id} · 置信度 ${result.confidence} / 阈值 ${result.threshold} · Agent：${result.agent_label}`}
                />
                <div style={{ marginTop: 10, fontSize: 11.5, color: '#5c6862' }}>
                  意图：{result.intent_label} · 平台：{result.platform} · 输入：
                  {result.inputs?.length ? result.inputs.join(' / ') : '无'}
                </div>
                <div className="ops-route-chain">
                  {(result.available_skills || []).map((skill: string) => (
                    <span className="ops-route-skill" key={skill}>{skill}</span>
                  ))}
                </div>
                {result.unavailable_skills?.length ? (
                  <div style={{ marginTop: 8, fontSize: 11, color: '#7d5410' }}>
                    未就绪 Skill：
                    {result.unavailable_skills.map((item: any) => `${item.name}（${item.status}）`).join('、')}
                  </div>
                ) : null}
                {result.fallback_notes?.length ? (
                  <div style={{ marginTop: 8, fontSize: 11, color: '#7d5410' }}>
                    {result.fallback_notes.join('；')}
                  </div>
                ) : null}
              </>
            )}
          </Col>
        </Row>
      </Card>

      <Card
        title="Tool Discovery（P0）"
        extra={<Tag color={searchResult?.source === 'mcp_tool' ? 'green' : 'gold'}>{searchResult?.source || '待检索'}</Tag>}
        style={{ marginBottom: 14 }}
      >
        <Space.Compact style={{ width: '100%', marginBottom: 10 }}>
          <Select
            style={{ width: 150 }}
            value="tool"
            options={[{ value: 'tool', label: '检索业务工具' }]}
            disabled
          />
          <input
            value={searchQuery}
            onChange={(event) => setSearchQuery(event.target.value)}
            onKeyDown={(event) => { if (event.key === 'Enter') runToolSearch(); }}
            placeholder="例如：查询竞品价格 / 校验 Listing 禁词"
            style={{ flex: 1, height: 32, border: '1px solid #d9d9d9', borderLeft: 0, borderRight: 0, padding: '0 11px', outline: 'none' }}
          />
          <Button type="primary" loading={searching} onClick={runToolSearch}>检索 Top5</Button>
        </Space.Compact>
        {searchResult?.tools?.length ? (
          <Table
            rowKey="name"
            size="small"
            pagination={false}
            dataSource={searchResult.tools}
            columns={[
              { title: '工具', dataIndex: 'name', width: 180, render: (value: string) => <span className="ops-mono">{value}</span> },
              { title: '领域', dataIndex: 'domain', width: 100, render: (value: string) => <Tag color="blue">{value}</Tag> },
              { title: 'Scope', dataIndex: 'scopes', render: (value: string[]) => (value || []).map((item) => <Tag key={item}>{item}</Tag>) },
              { title: '风险', dataIndex: 'risk_level', width: 80, render: (value: string) => <Tag color={value === 'MEDIUM' ? 'gold' : 'green'}>{value}</Tag> },
              { title: '分数', dataIndex: 'score', width: 70 },
              { title: '说明', dataIndex: 'description' },
            ]}
          />
        ) : (
          <Alert type="info" showIcon message="点击「检索 Top5」演示 Tool Discovery：先缩小工具范围，再获取 Schema 调用。" />
        )}
      </Card>

      <Card
        title="MCP 工具层"
        extra={<Button size="small" onClick={() => navigate('/mcp')}>查看工具目录</Button>}
      >
        <Space wrap>
          <Tag color="blue">{platformTools.length} 个业务工具</Tag>
          <Typography.Text type="secondary">
            工具授权与审计由 MCP 平台统一管理（8190）。
          </Typography.Text>
        </Space>
      </Card>
    </div>
  );
}
