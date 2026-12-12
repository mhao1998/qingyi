import {
  CheckCircleOutlined,
  DownloadOutlined,
  PlayCircleOutlined,
  ReloadOutlined,
  StopOutlined,
} from '@ant-design/icons';
import {
  Alert,
  Button,
  Card,
  Col,
  Collapse,
  Descriptions,
  Divider,
  Empty,
  Form,
  Input,
  Modal,
  Row,
  Space,
  Steps,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api } from '../api/client';
import AgentPipeline from '../ops/AgentPipeline';
import { downloadUrl } from '../download';
import { complianceStatusLabel, taskStatusColor, taskStatusLabel } from '../status';
import { GATE_NAMES } from '../task-progress';
import type {
  EvidenceItem,
  ListingDraft,
  MaterialMatch,
  OpportunityCard,
  ProductBrief,
  ReviewIssue,
  RunEvent,
  Task,
  TaskStateResponse,
} from '../types';
import { errorText } from '../error-text';

const { Text, Title } = Typography;

const AGENT_ROLES = [
  {
    agent: '选品洞察 Agent',
    nodes: ['selection_insight', 'product_brief'],
    skills: 'market_research / competitor_analysis / review_insight / product_strategy / ProductBrief',
  },
  {
    agent: 'Listing 创作 Agent',
    nodes: ['listing_creation'],
    skills: 'keyword_research / listing_creative / listing_lint / spec_consistency',
  },
  {
    agent: '素材匹配 Agent（RAG 子图）',
    nodes: ['material_matching', 'material_need_analysis', 'material_rerank', 'material_finalize'],
    skills: 'need 分析 / 混合召回 / 精排 / 兜底',
  },
  {
    agent: '合规审核 Agent',
    nodes: ['compliance_review'],
    skills: '规则 / IP / 声明证据 / 语义复核 / 局部重写',
  },
];

export default function TaskDetailPage() {
  const { taskId = '' } = useParams();
  const navigate = useNavigate();
  const [task, setTask] = useState<Task>();
  const [stateResponse, setStateResponse] = useState<TaskStateResponse>();
  const [evidence, setEvidence] = useState<EvidenceItem[]>([]);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [materialReview, setMaterialReview] = useState<Record<string, any>>();
  const [listingImages, setListingImages] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedOpportunity, setSelectedOpportunity] = useState<string>();
  const [ignoreOpen, setIgnoreOpen] = useState(false);
  const [ignoreReason, setIgnoreReason] = useState('');
  const [activeTab, setActiveTab] = useState('overview');
  const [packageText, setPackageText] = useState('');
  const [packageFormat, setPackageFormat] = useState<'json' | 'markdown'>('json');

  const load = async () => {
    if (!taskId) return;
    setLoading(true);
    try {
      const [taskData, stateData] = await Promise.all([api.getTask(taskId), api.getState(taskId)]);
      setTask(taskData);
      setStateResponse(stateData);
      api.getEvidence(taskId).then(setEvidence).catch(() => setEvidence([]));
      api.getEvents(taskId).then(setEvents).catch(() => setEvents([]));
      api
        .getTaskMaterials(taskId)
        .then((data) => {
          setMaterialReview(data?.review_summary);
          setListingImages(data?.listing_images || []);
        })
        .catch(() => setMaterialReview(undefined));
      const candidates = stateData.state?.opportunity_candidates || [];
      if (candidates.length > 0) {
        setSelectedOpportunity((current) => current || candidates[0].opportunity_id);
      }
    } catch (error: any) {
      message.error(errorText(error, '加载任务失败'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [taskId]);

  const values = stateResponse?.state || {};
  const candidate = values.candidate;
  const candidates: OpportunityCard[] = values.opportunity_candidates || [];
  const brief: ProductBrief | undefined = values.product_brief;
  const draft: ListingDraft | undefined = values.listing_draft;
  const materials: MaterialMatch[] = values.material_matches || [];
  const issues: ReviewIssue[] = values.review_issues || [];
  const report = values.compliance_report || {};
  const gate = stateResponse?.gate?.code;

  const steps = useMemo(() => {
    const nodeIndex: Record<string, number> = {
      selection_insight: 0,
      gate_g1: 1,
      product_brief: 2,
      gate_g2: 3,
      listing_creation: 4,
      material_matching: 5,
      gate_g3: 6,
      compliance_review: 7,
      gate_g4: 8,
      finalize: 9,
    };
    const byGate = gate === 'G1' ? 1 : gate === 'G2' ? 3 : gate === 'G3' ? 6 : gate === 'G4' ? 8 : undefined;
    const runtimeCurrent =
      stateResponse?.status === 'COMPLETED' ? 9 : byGate ?? nodeIndex[task?.current_node || ''] ?? 0;
    // 运行时节点索引 → 展示索引：G2 后插入「供应商打样」，内容包后插入「测款复盘」
    const displayIndex: Record<number, number> = { 0: 0, 1: 1, 2: 2, 3: 3, 4: 5, 5: 6, 6: 7, 7: 8, 8: 9, 9: 10 };
    const current = displayIndex[runtimeCurrent] ?? 0;
    return {
      current,
      aiCurrent: runtimeCurrent,
      items: [
        { title: '选品洞察 Agent' },
        { title: 'G1 选题确认' },
        { title: '产品方案' },
        { title: 'G2 方案确认' },
        { title: '供应商打样（线下）' },
        { title: 'Listing 创作' },
        { title: '素材匹配（RAG 子图）' },
        { title: 'G3 素材任务' },
        { title: '合规审核 Agent' },
        { title: 'G4 内容审核' },
        { title: '完成' },
        { title: '测款复盘（线下）' },
      ],
    };
  }, [gate, stateResponse?.status, task?.current_node]);

  const agentRows = useMemo(
    () =>
      AGENT_ROLES.map((role) => {
        const roleEvents = events
          .filter((event) => role.nodes.includes(event.node))
          .slice()
          .sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)));
        const latest = roleEvents[0];
        let status = '未运行';
        if (latest?.event_type === 'NODE_COMPLETED') status = '完成';
        else if (latest?.event_type === 'NODE_STARTED') status = '运行中';
        else if (latest?.event_type?.includes('GATE')) status = '等待确认';
        else if (latest) status = latest.status || '—';
        else if (role.nodes.includes('finalize') && stateResponse?.status === 'COMPLETED') status = '完成';
        return {
          ...role,
          nodesLabel: role.nodes.join(' / '),
          status,
          summary: String(latest?.output_summary || latest?.error || '—').slice(0, 140),
        };
      }),
    [events, stateResponse?.status],
  );

  const agentDecisionRows = useMemo(() => {
    const selected = candidates[0];
    return [
      {
        agent: '选品洞察 Agent',
        decision: selected
          ? `${candidates.length} 个机会，推荐 ${selected.recommended_action}：${selected.product_name}`
          : '尚未产出机会卡',
        basis: brief
          ? `综合分 ${selected?.score?.overall ?? '—'} · 目标价 ${brief.target_price} · 目标毛利 ${(Number(brief.target_margin) * 100).toFixed(1)}% · MOQ ${brief.moq}`
          : selected
            ? `综合分 ${selected.score?.overall ?? '—'} · 价格带 ${selected.price_band}`
            : '—',
        human: 'G1 选题确认 / G2 方案确认',
      },
      {
        agent: 'Listing 创作 Agent',
        decision: draft
          ? `标题 ${draft.title.length} 字符 · ${draft.bullet_points.length} 条五点 · Lint ${(draft.lint_issues || []).length} 个问题`
          : '尚未生成 Listing',
        basis: draft ? `关键词覆盖：${draft.search_terms ? '已生成' : '—'} · 证据由合规 Agent 复核` : '—',
        human: 'G4 内容审核',
      },
      {
        agent: '素材匹配 Agent（RAG 子图）',
        decision: (values.material_matches || []).length
          ? `${(values.material_matches || []).length} 个素材匹配 · 任务 ${values.material_task_id || '—'}`
          : '尚未匹配素材',
        basis: 'need 分析 → 混合召回 → 精排 → 兜底',
        human: 'G3 素材任务',
      },
      {
        agent: '合规审核 Agent',
        decision: report.status ? `审核结论：${complianceStatusLabel(report.status)}` : '尚未审核',
        basis: `ERROR ${report.error_count ?? '—'} · WARNING ${report.warning_count ?? '—'} · 重写 ${report.rewrite_rounds ?? '—'} 轮`,
        human: 'G4 内容审核',
      },
    ];
  }, [candidates, brief, draft, report, values.material_matches, values.material_task_id]);

  const gateEvents = useMemo(    () =>
      events
        .filter((event) => event.event_type.startsWith('GATE_'))
        .slice()
        .sort((a, b) => String(b.created_at).localeCompare(String(a.created_at))),
    [events],
  );
  const resumeCount = gateEvents.filter((event) => event.event_type === 'GATE_RESUMED').length;
  const uniqueNodes = useMemo(() => Array.from(new Set(events.map((event) => event.node))), [events]);

  const runTask = async () => {
    try {
      await api.runTask(taskId);
      message.success('已推进到当前 Gate');
      await load();
    } catch (error: any) {
      message.error(errorText(error, '运行失败'));
    }
  };

  const resume = async (gateCode: string, action: string, payload: Record<string, unknown>, reason = '') => {
    try {
      await api.resumeGate(taskId, gateCode, {
        gate_code: gateCode,
        action,
        operator: 'workbench',
        reason,
        payload,
      });
      message.success(`${gateCode} 已处理`);
      await load();
    } catch (error: any) {
      message.error(errorText(error, 'Gate 处理失败'));
    }
  };

  const handlePipelineSelect = (key: string) => {
    switch (key) {
      case 'selection':
        if (task?.candidate_id) {
          navigate(`/selection?product=${task.candidate_id}`);
        } else {
          setActiveTab('overview');
        }
        break;
      case 'listing':
        navigate(`/content?task=${taskId}`);
        break;
      case 'material':
      case 'G3':
        navigate(`/materials?task=${taskId}`);
        break;
      case 'compliance':
      case 'G4':
        setActiveTab('review');
        break;
      case 'done':
        setActiveTab('package');
        break;
      case 'sampling':
      case 'testrun':
        message.info('线下环节，暂未接入系统页面');
        break;
      default:
        setActiveTab('overview');
    }
  };

  const pipelineActiveKey =
    activeTab === 'listing'
      ? 'listing'
      : activeTab === 'material'
        ? 'material'
        : activeTab === 'review'
          ? 'compliance'
          : activeTab === 'package'
            ? 'done'
            : '';

  const rereview = async () => {
    try {
      const res = await api.rereviewTask(taskId);
      if (res.status === 'COMPLETED') {
        message.success('重新审核通过');
      } else {
        message.warning('重新审核未通过，请查看审核问题');
      }
      await load();
    } catch (error: any) {
      message.error(errorText(error, '重新审核失败'));
    }
  };

  const nextStep = (() => {
    if (!task) return null;
    if (task.status === 'REVIEW_STALE' || values.review_status === 'STALE') {
      return {
        label: '重新审核内容',
        hint: `内容已更新到 r${values.content_revision ?? task.content_revision}，旧合规报告不再覆盖，需重新审核后才能上架`,
        action: rereview,
      };
    }
    if (task.status === 'RUNNING') {
      return {
        label: '刷新进度',
        hint: 'AI 链路正在执行，会停在下一个 Gate 等人工确认',
        action: load,
      };
    }
    if (task.status === 'WAITING_GATE') {
      if (gate === 'G3') {
        return {
          label: '去素材库确认',
          hint: 'G3 需要全部素材 need 确认合格后才能通过',
          action: () => navigate(`/materials?task=${taskId}`),
        };
      }
      if (gate === 'G4') {
        return {
          label: '去内容审核',
          hint: `合规结论 ${complianceStatusLabel(report.status)} · ERROR ${report.error_count ?? 0} · WARNING ${report.warning_count ?? 0}`,
          action: () => setActiveTab('review'),
        };
      }
      return {
        label: `处理 ${gate || 'Gate'} ${GATE_NAMES[gate || ''] || ''}`.trim(),
        hint: '在下方 Gate 卡片确认后继续',
        action: () => setActiveTab('overview'),
      };
    }
    if (task.status === 'COMPLETED') {
      if (values.amazon_run) {
        return {
          label: '查看已生成上架包',
          hint: `run ${values.amazon_run.id} · ${values.amazon_run.status}`,
          action: () => navigate(`/amazon?task=${taskId}`),
        };
      }
      return {
        label: '生成 Amazon 上架包',
        hint: '内容已定稿，生成上架包并回写任务后即可交付',
        action: () => navigate(`/amazon?task=${taskId}`),
      };
    }
    if (task.status === 'FAILED') {
      return {
        label: '查看审核问题',
        hint: '链路执行失败，先看合规与 Lint 问题',
        action: () => setActiveTab('review'),
      };
    }
    if (task.status === 'CREATED') {
      return { label: '启动 AI 链路', hint: '启动后会依次产出机会、方案、Listing 与素材匹配', action: runTask };
    }
    return null;
  })();

  const approve = async () => {
    if (gate === 'G1') {
      if (!selectedOpportunity) {
        message.warning('请先选择一个机会');
        return;
      }
      await resume('G1', 'APPROVE', { opportunity_id: selectedOpportunity });
    } else if (gate === 'G2') {
      if (!brief) return;
      await resume('G2', 'APPROVE', { brief_id: brief.brief_id });
    } else if (gate === 'G3') {
      await resume('G3', 'APPROVE', { material_task_id: values.material_task_id });
    } else if (gate === 'G4') {
      await resume('G4', 'APPROVE', {});
    }
  };

  const regenerate = async (needId: string) => {
    try {
      await api.regenerateMaterial(taskId, needId);
      message.success(`已重做 ${needId}`);
      await load();
    } catch (error: any) {
      message.error(errorText(error, '重做失败'));
    }
  };

  const exportPackage = async (format: 'json' | 'markdown') => {
    try {
      const data = await api.getPackage(taskId, format);
      setPackageFormat(format);
      setPackageText(format === 'markdown' ? data.markdown || '' : JSON.stringify(data, null, 2));
      setActiveTab('package');
    } catch (error: any) {
      message.error(errorText(error, '导出失败'));
    }
  };

  const downloadPackage = () => {
    const blob = new Blob([packageText], {
      type: packageFormat === 'markdown' ? 'text/markdown;charset=utf-8' : 'application/json;charset=utf-8',
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = `${taskId}-package.${packageFormat === 'markdown' ? 'md' : 'json'}`;
    anchor.click();
    URL.revokeObjectURL(url);
  };

  const materialColumns: ColumnsType<MaterialMatch> = [
    { title: 'need_id', dataIndex: 'need_id', width: 130 },
    {
      title: '状态',
      dataIndex: 'status',
      width: 110,
      render: (value: string) => (
        <Tag color={value === 'MATCHED' ? 'green' : 'orange'}>{value}</Tag>
      ),
    },
    { title: '素材类型', dataIndex: 'asset_type', width: 150 },
    { title: 'material_id', dataIndex: 'material_id', render: (value: string | null) => value || '-' },
    { title: '精排分', dataIndex: 'rerank_score', width: 90 },
    {
      title: '候选',
      width: 80,
      render: (_, record) => record.candidates?.length || 0,
    },
    {
      title: '操作',
      width: 100,
      render: (_, record) => (
        <Button size="small" onClick={() => regenerate(record.need_id)}>
          重做
        </Button>
      ),
    },
  ];

  const issueColumns: ColumnsType<ReviewIssue> = [
    {
      title: '级别',
      dataIndex: 'level',
      width: 90,
      render: (value: string) => <Tag color={value === 'ERROR' ? 'red' : 'orange'}>{value}</Tag>,
    },
    { title: '类型', dataIndex: 'issue_type', width: 110 },
    { title: '字段', dataIndex: 'target_field', width: 160 },
    { title: '问题', dataIndex: 'message' },
    {
      title: '命中规则',
      dataIndex: 'rule_id',
      width: 190,
      render: (value: string | null | undefined) =>
        value ? <span className="ops-mono">{value}</span> : <Text type="secondary">—</Text>,
    },
    { title: '建议', dataIndex: 'suggestion' },
  ];

  const evidenceColumns: ColumnsType<EvidenceItem> = [
    { title: 'evidence_id', dataIndex: 'id', width: 240 },
    { title: '类型', dataIndex: 'evidence_type', width: 150 },
    { title: '来源', dataIndex: 'source_url', width: 240 },
    { title: '原文', dataIndex: 'quote' },
  ];

  const eventColumns: ColumnsType<RunEvent> = [
    { title: '节点', dataIndex: 'node', width: 180 },
    { title: '事件', dataIndex: 'event_type', width: 180 },
    { title: '状态', dataIndex: 'status', width: 100 },
    { title: '耗时(ms)', dataIndex: 'duration_ms', width: 100 },
    { title: '摘要/错误', render: (_, record) => record.error || record.output_summary || '-' },
    { title: '时间', dataIndex: 'created_at', width: 180 },
  ];

  const gateCard = () => {
    if (!stateResponse) return null;
    if (stateResponse.status === 'COMPLETED') {
      return <Alert type="success" showIcon message="任务已完成，可导出内容包。" />;
    }
    if (!gate) {
      return (
        <Alert
          type="info"
          showIcon
          message="当前没有等待中的 Gate，点击运行推进流程。"
          action={<Button size="small" onClick={runTask}>运行</Button>}
        />
      );
    }
    return (
      <Card
        title={`当前 Gate：${gate} ${GATE_NAMES[gate] || ''}`}
        extra={<Tag color="gold">WAITING</Tag>}
      >
        {gate === 'G1' && (
          <Space direction="vertical" style={{ width: '100%' }}>
            <Text type="secondary">选择一个机会卡，G1 会校验 opportunity_id 属于本轮候选。</Text>
            <Space wrap>
              {candidates.map((item) => (
                <Button
                  key={item.opportunity_id}
                  type={selectedOpportunity === item.opportunity_id ? 'primary' : 'default'}
                  onClick={() => setSelectedOpportunity(item.opportunity_id)}
                >
                  {item.product_name}（{item.score?.overall} 分）
                </Button>
              ))}
            </Space>
            <Button type="primary" icon={<CheckCircleOutlined />} onClick={approve}>
              确认选题
            </Button>
          </Space>
        )}
        {gate === 'G2' && brief && (
          <Space direction="vertical" style={{ width: '100%' }}>
            <Text>方案：{brief.product_name}</Text>
            <Text>目标价：{brief.target_price} / 目标毛利：{brief.target_margin}</Text>
            <Button type="primary" icon={<CheckCircleOutlined />} onClick={approve}>
              确认方案
            </Button>
          </Space>
        )}
        {gate === 'G3' && (
          <Space direction="vertical" style={{ width: '100%' }}>
            <Text>素材任务：{values.material_task_id || '-'}</Text>
            <Text type="secondary">可先在素材页重做单个 need，再确认。</Text>
            <Button type="primary" icon={<CheckCircleOutlined />} onClick={approve}>
              确认素材任务
            </Button>
          </Space>
        )}
        {gate === 'G4' && (
          <Space direction="vertical" style={{ width: '100%' }}>
            <Text>审核结论：{report.summary || '-'}</Text>
            <Space>
              <Button type="primary" icon={<CheckCircleOutlined />} onClick={approve}>
                通过内容审核
              </Button>
              <Button danger icon={<StopOutlined />} onClick={() => setIgnoreOpen(true)}>
                知情忽略
              </Button>
            </Space>
          </Space>
        )}
      </Card>
    );
  };

  const overviewTab = (
    <Space direction="vertical" style={{ width: '100%' }} size="middle">
      {nextStep ? (
        <Alert
          type={
            task?.status === 'FAILED' || task?.status === 'REVIEW_STALE'
              ? 'warning'
              : task?.status === 'COMPLETED'
                ? 'success'
                : 'info'
          }
          showIcon
          message={`下一步：${nextStep.label}`}
          description={nextStep.hint}
          action={
            <Button size="small" type="primary" onClick={nextStep.action}>
              {nextStep.label}
            </Button>
          }
        />
      ) : null}
      <AgentPipeline
        currentIndex={steps.current}
        taskStatus={stateResponse?.status || task?.status || 'CREATED'}
        waitingGate={gate}
        activeKey={pipelineActiveKey}
        onSelect={handlePipelineSelect}
      />
      {gateCard()}
      <Card
        size="small"
        title="任务来源"
        extra={<Tag color="blue">{candidate ? '选品采集' : '手工创建'}</Tag>}
      >
        <Descriptions
          size="small"
          column={3}
          items={[
            {
              key: 'source',
              label: '来源',
              children: candidate?.source || task?.candidate_source || (candidate ? '选品采集' : '手工创建'),
            },
            { key: 'candidate', label: '候选 ID', children: candidate?.id || task?.candidate_id || '—' },
            {
              key: 'platform',
              label: '平台 / 站点',
              children: `${task?.platform || '—'} / ${task?.site || '—'}`,
            },
            {
              key: 'title',
              label: '候选标题',
              children: candidate?.title || task?.candidate_title || task?.product_name || '—',
              span: 2,
            },
            { key: 'shop', label: '店铺', children: candidate?.shop || '—' },
            {
              key: 'price',
              label: '候选价格',
              children: candidate ? `${candidate.price ?? '—'} ${candidate.currency || ''}` : '—',
            },
            {
              key: 'created',
              label: '创建时间',
              children: String(task?.created_at || '').replace('T', ' ').slice(0, 19) || '—',
            },
            {
              key: 'link',
              label: '原始链接',
              children: candidate?.url ? (
                <a href={candidate.url} target="_blank" rel="noreferrer">
                  打开候选页
                </a>
              ) : (
                '—'
              ),
            },
          ]}
        />
      </Card>
      {values.shopee_market ? (
        <Card
          size="small"
          title="Shopee 市场快照（知虾 T+1）"
          extra={
            <Tag color="blue">
              {String(values.shopee_market.site || '').toUpperCase()} · {values.shopee_market.date || '—'}
            </Tag>
          }
        >
          <Descriptions
            size="small"
            column={4}
            items={(values.shopee_market.overview || []).map((row: any) => ({
              key: 'overview',
              label: '站点 30 天销量 / GMV',
              children: `${Number(row.sales30day || 0).toLocaleString('en-US')} 件 / ฿${Number(
                row.gmv30day || 0,
              ).toLocaleString('en-US', { maximumFractionDigits: 0 })}`,
            }))}
          />
          <Table
            size="small"
            rowKey="category_id"
            pagination={false}
            style={{ marginTop: 8 }}
            dataSource={values.shopee_market.top_categories || []}
            columns={[
              {
                title: '一级类目',
                dataIndex: 'category_name_cn',
                render: (value: string, record: any) => value || record.category_name || record.category_id,
              },
              {
                title: '30 天销量',
                dataIndex: 'sales30day',
                width: 130,
                render: (value: number) => Number(value || 0).toLocaleString('en-US'),
              },
              {
                title: '30 天 GMV',
                dataIndex: 'gmv30day',
                width: 150,
                render: (value: number) =>
                  `฿${Number(value || 0).toLocaleString('en-US', { maximumFractionDigits: 0 })}`,
              },
              {
                title: '商品数',
                dataIndex: 'item_count',
                width: 110,
                render: (value: number) => Number(value || 0).toLocaleString('en-US'),
              },
            ]}
          />
        </Card>
      ) : null}
      <Card
        size="small"
        title="Agent 决策（人工只看结果）"
        extra={<Tag color="green">自动产出</Tag>}
      >
        <Alert
          type="success"
          showIcon
          style={{ marginBottom: 8 }}
          message="价格、成本、关键词、卖点、规格都由 Agent 产出；人工只在 G1-G4 点击确认/驳回。"
          description="当前 Agent 是规则 + 技能编排，不是自由对话；决策依据来自机会卡、ProductBrief、Listing、素材和合规报告。"
        />
        <Table
          size="small"
          rowKey="agent"
          pagination={false}
          dataSource={agentDecisionRows}
          scroll={{ x: 980 }}
          columns={[
            { title: 'Agent', dataIndex: 'agent', width: 200 },
            { title: 'Agent 自主判断', dataIndex: 'decision', width: 360 },
            { title: '依据', dataIndex: 'basis' },
            { title: '人工动作', dataIndex: 'human', width: 150, render: (value: string) => <Tag color="gold">{value}</Tag> },
          ]}
        />
      </Card>
      <Card
        size="small"
        title="Agent 协作（本任务）"
        extra={<Text type="secondary">LangGraph 节点 → Agent</Text>}
      >
        <Table
          size="small"
          rowKey="agent"
          pagination={false}
          dataSource={agentRows}
          scroll={{ x: 860 }}
          columns={[
            { title: 'Agent', dataIndex: 'agent', width: 180 },
            { title: '节点', dataIndex: 'nodesLabel', width: 230 },
            { title: '技能', dataIndex: 'skills' },
            {
              title: '状态',
              dataIndex: 'status',
              width: 100,
              render: (value: string) => (
                <Tag color={value === '完成' ? 'green' : value === '运行中' ? 'processing' : value === '等待确认' ? 'gold' : 'default'}>
                  {value}
                </Tag>
              ),
            },
            { title: '最近事件', dataIndex: 'summary', ellipsis: true },
          ]}
        />
        <div style={{ marginTop: 8 }}>
          <Text type="secondary">实际执行节点（{uniqueNodes.length}）：</Text>
          <Space wrap size={4} style={{ marginTop: 4 }}>
            {uniqueNodes.map((node) => <Tag key={node}>{node}</Tag>)}
          </Space>
        </div>
      </Card>
      <Card
        size="small"
        title="中断与恢复（Checkpoint）"
        extra={<Text type="secondary">LangGraph interrupt + SQLite</Text>}
      >
        <Descriptions
          size="small"
          column={3}
          items={[
            { key: 'thread', label: '线程 ID', children: taskId },
            {
              key: 'gate',
              label: '当前 Gate',
              children: gate ? `${gate} ${GATE_NAMES[gate] || ''}`.trim() : '—',
            },
            { key: 'resume', label: '已恢复次数', children: resumeCount },
            { key: 'status', label: '任务状态', children: taskStatusLabel(stateResponse?.status) },
            { key: 'store', label: 'Checkpoint', children: 'SqliteSaver（重启可恢复）' },
            { key: 'next', label: '下一个节点', children: stateResponse?.next?.join(', ') || '—' },
          ]}
        />
        {gateEvents.length ? (
          <Table
            size="small"
            rowKey="id"
            pagination={false}
            style={{ marginTop: 8 }}
            dataSource={gateEvents}
            columns={[
              { title: '时间', dataIndex: 'created_at', width: 180 },
              {
                title: 'Gate',
                dataIndex: 'node',
                width: 90,
                render: (value: string) => String(value || '').replace('gate_', '').toUpperCase(),
              },
              {
                title: '事件',
                dataIndex: 'event_type',
                width: 190,
                render: (value: string) =>
                  ({
                    GATE_WAITING: '挂起等待人工',
                    GATE_RESUME_REQUESTED: '提交恢复请求',
                    GATE_RESUMED: '从 Checkpoint 恢复',
                  })[value] || value,
              },
              { title: '操作 / 原因', render: (_, record) => record.output_summary || record.error || '—' },
            ]}
          />
        ) : (
          <Text type="secondary">本任务还没有发生 Gate 中断。</Text>
        )}
      </Card>
      <Card title="机会卡">
        {candidates.length === 0 ? (
          <Empty description="还没有选品结果，先运行任务" />
        ) : (
          <Row gutter={[12, 12]}>
            {candidates.map((item) => (
              <Col xs={24} md={8} key={item.opportunity_id}>
                <Card
                  size="small"
                  title={item.product_name}
                  extra={<Tag color={item.recommended_action === 'GO' ? 'green' : 'gold'}>{item.recommended_action}</Tag>}
                >
                  <Descriptions
                    size="small"
                    column={1}
                    items={[
                      { key: 'overall', label: '综合分', children: item.score?.overall },
                      { key: 'price', label: '价格带', children: item.price_band },
                      { key: 'margin', label: '预估净利率', children: item.estimated_margin },
                      { key: 'evidence', label: '证据数', children: item.evidence_ids?.length || 0 },
                    ]}
                  />
                  <Divider style={{ margin: '8px 0' }} />
                  <Space wrap>
                    {item.risks?.map((risk) => <Tag key={risk}>{risk}</Tag>)}
                  </Space>
                </Card>
              </Col>
            ))}
          </Row>
        )}
      </Card>
      {brief && (
        <Card title="ProductBrief">
          <Descriptions
            size="small"
            column={2}
            items={[
              { key: 'name', label: '产品', children: brief.product_name },
              { key: 'user', label: '目标用户', children: brief.target_user },
              { key: 'core', label: '主卖点', children: brief.core_selling_point },
              { key: 'price', label: '目标价', children: brief.target_price },
              { key: 'margin', label: '目标毛利', children: brief.target_margin },
              { key: 'moq', label: 'MOQ', children: brief.moq },
              { key: 'lead', label: '交期', children: `${brief.lead_time_days} 天` },
              { key: 'evidence', label: '证据数', children: brief.evidence_ids?.length || 0 },
            ]}
          />
        </Card>
      )}
    </Space>
  );

  const downloadRunZip = (runId: string) => {
    downloadUrl(`/api/amazon/runs/${runId}/package.zip`)
      .then((filename) => message.success(`已保存：${filename}`))
      .catch((error) => message.error(errorText(error, '下载上架包失败')));
  };

  const imageMaxRule = (report.rules || []).find((rule: any) => String(rule.id).includes('images.max'));
  const imageRecommendRule = (report.rules || []).find((rule: any) =>
    String(rule.id).includes('images.recommended'),
  );

  const listingTab = draft ? (
    <Space direction="vertical" style={{ width: '100%' }} size="middle">
      {values.compliance_report?.stale || task?.status === 'REVIEW_STALE' ? (
        <Alert
          type="warning"
          showIcon
          message={`内容已更新到 r${draft.content_revision}，当前审核报告已过期`}
          description="原合规报告只覆盖旧版本。请重新审核后再导出或上架，避免用未审文案发布。"
          action={
            <Button size="small" type="primary" onClick={rereview}>
              重新审核
            </Button>
          }
        />
      ) : null}
      {values.amazon_run ? (
        <Alert
          type="success"
          showIcon
          message={`Amazon 上架包：${values.amazon_run.run_id}`}
          description={`${values.amazon_run.title || ''} · ${values.amazon_run.linked_at || ''}`}
          action={
            <Space size={6}>
              <Button size="small" onClick={() => navigate(`/amazon?task=${taskId}`)}>
                打开上架页
              </Button>
              <Button
                size="small"
                onClick={() => downloadRunZip(values.amazon_run.run_id)}
              >
                下载 ZIP
              </Button>
            </Space>
          }
        />
      ) : null}
      <Card
        size="small"
        title={`Listing 图片清单（${listingImages.length} 张）`}
        extra={
          <Space size={4}>
            {imageMaxRule ? <Tag>上限 {imageMaxRule.value} 张</Tag> : null}
            {imageRecommendRule ? (
              <Tag color={listingImages.length >= Number(imageRecommendRule.value) ? 'green' : 'gold'}>
                建议 {imageRecommendRule.value} 张
              </Tag>
            ) : null}
          </Space>
        }
      >
        {listingImages.length ? (
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            {listingImages.map((image: any, index: number) => (
              <div
                key={image.asset_id || index}
                style={{ width: 132, border: '1px solid #eeeae0', borderRadius: 10, padding: 8 }}
              >
                <div
                  style={{
                    height: 84,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    background: '#faf8f3',
                    borderRadius: 6,
                    overflow: 'hidden',
                  }}
                >
                  {image.asset?.url ? (
                    <img
                      src={image.asset.url}
                      alt={image.role}
                      style={{ maxWidth: '100%', maxHeight: '100%' }}
                    />
                  ) : (
                    <Text type="secondary" style={{ fontSize: 11 }}>无预览</Text>
                  )}
                </div>
                <div style={{ marginTop: 6, fontSize: 11.5, fontWeight: 600 }}>
                  {index + 1}. {image.role}
                </div>
                <div className="ops-mono" style={{ fontSize: 10.5, color: '#8a948e' }}>
                  {image.width}×{image.height}
                </div>
                <div
                  className="ops-mono"
                  title={image.asset_id}
                  style={{
                    fontSize: 10.5,
                    color: '#8a948e',
                    whiteSpace: 'nowrap',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                  }}
                >
                  {image.asset_id}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <Empty description="还没有图片素材匹配结果，图片规则会按「待补」处理" />
        )}
      </Card>
      <Card
        title={`Listing r${draft.content_revision}`}
        extra={
          <Space size={6}>
            <Tag>{draft.status}</Tag>
            <Button size="small" onClick={() => navigate(`/content?task=${taskId}`)}>
              在内容创作打开
            </Button>
          </Space>
        }
      >
        <Title level={5}>{draft.title}</Title>
        <ol>
          {draft.bullet_points.map((bullet, index) => (
            <li key={index} style={{ marginBottom: 6 }}>{bullet}</li>
          ))}
        </ol>
        <Divider />
        <Text strong>描述</Text>
        <p>{draft.description}</p>
        <Text strong>Search Terms</Text>
        <p>{draft.search_terms}</p>
      </Card>
      <Card title={`Claims（${draft.claims?.length || 0}）`}>
        <Table
          size="small"
          rowKey="claim_id"
          pagination={false}
          dataSource={draft.claims}
          columns={[
            { title: '字段', dataIndex: 'field', width: 160 },
            { title: '声明', dataIndex: 'text' },
            { title: '状态', dataIndex: 'status', width: 100 },
            { title: '证据数', width: 80, render: (_, record) => record.evidence_ids?.length || 0 },
          ]}
        />
      </Card>
      <Card title={`Lint（${draft.lint_issues?.length || 0}）`}>
        {draft.lint_issues?.length ? (
          <Table
            size="small"
            rowKey={(record) => `${record.code}-${record.field}`}
            pagination={false}
            dataSource={draft.lint_issues}
            columns={[
              { title: '级别', dataIndex: 'level', width: 90 },
              { title: '代码', dataIndex: 'code', width: 180 },
              { title: '字段', dataIndex: 'field', width: 160 },
              { title: '问题', dataIndex: 'message' },
            ]}
          />
        ) : (
          <Empty description="没有 lint 问题" />
        )}
      </Card>
    </Space>
  ) : (
    <Empty description="还没有 Listing" />
  );

  const materialNodeStatus = (node: string) => {
    if (node === 'analyze_material_needs' && materials.length) return '完成';
    if (node === 'match_materials' && materials.length) return '完成';
    if (node === 'finalize_materials' && values.material_task_id) return '完成';
    const latest = events
      .filter((event) => event.node === node)
      .slice()
      .sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)))[0];
    if (!latest) return '未运行';
    if (latest.event_type === 'NODE_COMPLETED') return '完成';
    if (latest.event_type === 'NODE_FAILED') return '失败';
    return '运行中';
  };

  const materialTab = (
    <Space direction="vertical" style={{ width: '100%' }} size="middle">
      <Card
        size="small"
        title="RAG 子图（LangGraph）"
        extra={<Tag color="orange">不是 GraphRAG</Tag>}
      >
        <Space wrap size={8} style={{ marginBottom: 8 }}>
          {[
            ['analyze_material_needs', 'need 分析'],
            ['match_materials', '混合召回 + 精排'],
            ['finalize_materials', '素材任务'],
          ].map(([node, label], index) => (
            <Space key={node} size={4}>
              {index > 0 ? <Text type="secondary">→</Text> : null}
              <Tag color={materialNodeStatus(node) === '完成' ? 'green' : materialNodeStatus(node) === '失败' ? 'red' : 'default'}>
                {label}
              </Tag>
              <Text type="secondary">{materialNodeStatus(node)}</Text>
            </Space>
          ))}
        </Space>
        <Text type="secondary">
          内部检索：need 分析 → BM25 + 词频余弦混合召回 Top20 → weighted / RRF / WRRF → 精排 Top5 → 阈值 0.75 → 兜底图。
          父图只看到 material_matching 节点和 material_matches，need 与召回候选留在子图。
        </Text>
      </Card>
      <Card
        size="small"
        title="人工确认"
        extra={
          <Button size="small" onClick={() => navigate(`/materials?task=${taskId}`)}>
            去素材库确认
          </Button>
        }
      >
        <Space wrap size={8}>
          <Tag color="green">
            已确认 {materialReview?.approved ?? 0}/{materialReview?.total ?? materials.length}
          </Tag>
          {materialReview?.rejected ? <Tag color="red">驳回 {materialReview.rejected}</Tag> : null}
          {materialReview?.pending ? <Tag color="gold">待确认 {materialReview.pending}</Tag> : null}
          <Text type="secondary">G3 需要全部 need 确认合格后才能通过；驳回与待确认都会阻断</Text>
        </Space>
      </Card>
      <Card
        title={`素材匹配（${materials.length}）`}
        extra={
          <Button size="small" onClick={() => navigate(`/materials?task=${taskId}`)}>
            在素材库打开
          </Button>
        }
      >
        {materials.length ? (
          <Table
            size="small"
            rowKey="need_id"
            pagination={false}
            dataSource={materials}
            columns={materialColumns}
          />
        ) : (
          <Empty description="还没有素材匹配结果" />
        )}
      </Card>
    </Space>
  );

  const reviewTab = (
    <Space direction="vertical" style={{ width: '100%' }} size="middle">
      <Card
        title="审核结论"
        extra={
          <Space>
            <Tag
              color={
                report.status === 'PASSED' ? 'green' : report.status === 'ERROR' ? 'red' : 'gold'
              }
            >
              {complianceStatusLabel(report.status)}
            </Tag>
            {report.stale ? <Tag color="orange">报告已过期</Tag> : null}
          </Space>
        }
      >
        <Text type="secondary">
          这是合规 / IP / 声明 / 语义的机器审核；人工内容审核在「概览与 Gate」的 G4。
        </Text>
        <Descriptions
          size="small"
          column={3}
          style={{ marginTop: 8 }}
          items={[
            { key: 'summary', label: '摘要', children: report.summary || '-' },
            { key: 'error', label: 'ERROR', children: report.error_count ?? '-' },
            { key: 'warning', label: 'WARNING', children: report.warning_count ?? '-' },
            { key: 'issues', label: '问题数', children: report.issue_count ?? issues.length },
            { key: 'round', label: '重写轮次', children: report.rewrite_rounds ?? '-' },
            { key: 'run', label: '审核 Run', children: report.review_run_id || '-' },
          ]}
        />
        <div style={{ marginTop: 8 }}>
          <Text type="secondary">改写字段：</Text>
          {(report.changed_fields || []).length ? (
            <Space wrap size={4}>
              {(report.changed_fields || []).map((field: string) => <Tag key={field}>{field}</Tag>)}
            </Space>
          ) : (
            <Text type="secondary">无</Text>
          )}
        </div>
      </Card>
      <Card
        size="small"
        title={
          report.status
            ? `本次审核规则（${report.rule_count ?? (report.rules || []).length} 条）`
            : '审核规则（尚未执行）'
        }
        extra={
          <Space wrap size={4}>
            {report.platform ? <Tag color="blue">{report.platform}</Tag> : null}
            {(report.rule_versions || []).map((version: number) => (
              <Tag key={version}>v{version}</Tag>
            ))}
            <Link to={`/rules?task=${taskId}`}>去规则库</Link>
          </Space>
        }
      >
        {(report.rules || []).length ? (
          <Table
            size="small"
            rowKey="id"
            pagination={false}
            dataSource={report.rules}
            columns={[
              {
                title: '规则 ID',
                dataIndex: 'id',
                width: 300,
                render: (value: string) => <span className="ops-mono">{value}</span>,
              },
              { title: '类型', dataIndex: 'type', width: 110 },
              { title: '要求值', dataIndex: 'value', width: 160 },
              {
                title: '版本',
                dataIndex: 'version',
                width: 70,
                render: (value: number) => `v${value}`,
              },
              {
                title: '本次结果',
                width: 110,
                render: (_: unknown, rule: any) => {
                  const result =
                    rule.result ||
                    ((report.hit_rule_ids || []).includes(rule.id) ? 'hit' : 'pass');
                  const meta: Record<string, { color: string; label: string }> = {
                    hit: { color: 'red', label: '命中' },
                    no_data: { color: 'gold', label: '待补' },
                    manual: { color: 'blue', label: '人工确认' },
                    pass: { color: 'green', label: '通过' },
                  };
                  const current = meta[result] || meta.pass;
                  return <Tag color={current.color}>{current.label}</Tag>;
                },
              },
            ]}
          />
        ) : (
          <Alert
            type={report.status ? 'warning' : 'info'}
            showIcon
            message={report.status ? '这份报告没有记录规则快照' : '还没有跑过机器审核'}
            description={
              report.status
                ? '旧版本产生的报告只存了问题计数；重新运行审核（或内容改动后再审）会写入本次使用的规则 ID 与版本。'
                : '规则会在「合规审核」节点随 Listing 生成后执行；现在可以先去规则库核对本平台的规则版本与要求值。'
            }
            action={<Link to={`/rules?task=${taskId}`}>查看平台规则库</Link>}
          />
        )}
        <Text type="secondary" style={{ fontSize: 11 }}>
          规则来自 compliance_rule 表；「命中」按 review_issue.rule_id 回溯。
          {report.rule_count
            ? `其中 ${report.enforced_rule_count ?? '—'} 条由程序自动校验${
                (report.no_data_rule_ids || []).length
                  ? `，${(report.no_data_rule_ids || []).length} 条缺主图数据待补`
                  : ''
              }，其余为类目资质/披露等需人工确认的条款。`
            : ''}
          规则之外还会跑参数一致性、声明证据、IP 与语义检查。
        </Text>
      </Card>
      <Card title="审核流程">
        <Steps
          size="small"
          current={report.status === 'PASSED' ? 6 : 4}
          items={[
            { title: '规则校验' },
            { title: 'IP 筛查' },
            { title: '声明证据' },
            { title: '语义复核' },
            { title: '局部重写' },
            { title: 'G4 内容审核' },
          ]}
        />
      </Card>
      <Card title={`审核问题（${issues.length}）`}>
        {issues.length ? (
          <Table
            size="small"
            rowKey="issue_id"
            pagination={false}
            dataSource={issues}
            columns={issueColumns}
          />
        ) : (
          <Alert type="success" showIcon message="没有审核问题：0 ERROR / 0 WARNING" />
        )}
      </Card>
    </Space>
  );

  const evidenceTab = (
    <Collapse
      defaultActiveKey={['evidence']}
      items={[
        {
          key: 'evidence',
          label: `证据索引（${evidence.length}）`,
          children: (
            <Table
              size="small"
              rowKey="id"
              pagination={{ pageSize: 10 }}
              dataSource={evidence}
              columns={evidenceColumns}
            />
          ),
        },
        {
          key: 'events',
          label: `运行事件（${events.length}）`,
          children: (
            <Table
              size="small"
              rowKey="id"
              pagination={{ pageSize: 10 }}
              dataSource={events}
              columns={eventColumns}
            />
          ),
        },
      ]}
    />
  );

  const packageTab = (
    <Space direction="vertical" style={{ width: '100%' }} size="middle">
      <Space wrap>
        <Button onClick={() => exportPackage('json')}>加载 JSON</Button>
        <Button onClick={() => exportPackage('markdown')}>加载 Markdown</Button>
        <Button icon={<DownloadOutlined />} onClick={downloadPackage} disabled={!packageText}>
          下载 {packageFormat.toUpperCase()}
        </Button>
      </Space>
      <pre className="package-pre">{packageText || '点击上方按钮加载内容包'}</pre>
    </Space>
  );

  return (
    <div>
      <div className="page-crumb">
        <Link to="/tasks">商品任务</Link>
        <span className="page-crumb-sep">/</span>
        <span className="page-crumb-current">{task?.product_name || taskId}</span>
      </div>
      <div className="page-toolbar">
        <div>
          <Space align="center">
            <Title level={4} style={{ margin: 0 }}>
              {task?.product_name || taskId}
            </Title>
            {task && (
              <Tag color={taskStatusColor(task.status)}>{taskStatusLabel(task.status)}</Tag>
            )}
            {task?.candidate_id ? <Tag color="blue">候选任务</Tag> : null}
            {task && <Tag>r{task.content_revision}</Tag>}
            {task && (
              <Tag>
                AI 链路 {Math.min(steps.aiCurrent + 1, 10)}/10
                {task.status === 'COMPLETED' ? ' · 线下 2 项待执行' : ''}
              </Tag>
            )}
          </Space>
          <div className="app-subtitle">{taskId}</div>
        </div>
        <Space>
          {nextStep ? (
            <Button type="primary" onClick={nextStep.action}>
              {nextStep.label}
            </Button>
          ) : null}
          <Button icon={<ReloadOutlined />} onClick={load} loading={loading}>
            刷新
          </Button>
          <Button icon={<PlayCircleOutlined />} onClick={runTask}>
            运行
          </Button>
          {task?.candidate_id ? (
            <Button onClick={() => navigate(`/qualification?product=${task.candidate_id}`)}>
              合格判定
            </Button>
          ) : null}
          <Button onClick={() => navigate(`/eval?task=${taskId}`)}>评测</Button>
          <Button icon={<DownloadOutlined />} onClick={() => exportPackage('json')}>
            JSON
          </Button>
          <Button icon={<DownloadOutlined />} onClick={() => exportPackage('markdown')}>
            Markdown
          </Button>
        </Space>
      </div>

      <Card>
        <Tabs
          activeKey={activeTab}
          onChange={setActiveTab}
          items={[
            { key: 'overview', label: '概览与 Gate', children: overviewTab },
            { key: 'listing', label: 'Listing', children: listingTab },
            { key: 'material', label: '素材', children: materialTab },
            { key: 'review', label: '审核', children: reviewTab },
            { key: 'evidence', label: '证据与事件', children: evidenceTab },
            { key: 'package', label: '内容包', children: packageTab },
          ]}
        />
      </Card>

      <Modal
        title="知情忽略理由"
        open={ignoreOpen}
        onCancel={() => setIgnoreOpen(false)}
        onOk={async () => {
          if (!ignoreReason.trim()) {
            message.warning('请填写理由');
            return;
          }
          await resume('G4', 'IGNORE', {}, ignoreReason);
          setIgnoreOpen(false);
          setIgnoreReason('');
        }}
        okText="确认忽略"
      >
        <Form layout="vertical">
          <Form.Item label="理由" required>
            <Input.TextArea
              rows={4}
              value={ignoreReason}
              onChange={(event) => setIgnoreReason(event.target.value)}
              placeholder="例如：专利风险已由法务确认不落入权利要求"
            />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
