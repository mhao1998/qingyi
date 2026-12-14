import { DownloadOutlined, PlayCircleOutlined, ReloadOutlined } from '@ant-design/icons';
import {
  Alert,
  App,
  Button,
  Card,
  Form,
  Input,
  InputNumber,
  Modal,
  Space,
  Tabs,
  Tag,
  Typography,
} from 'antd';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api } from '../api/client';
import AgentPipeline from '../ops/AgentPipeline';
import AdviceCard from '../ops/task-detail/AdviceCard';
import GateAdviceCard from '../ops/task-detail/GateAdviceCard';
import TracePanel from '../ops/task-detail/TracePanel';
import {
  EvidenceTab,
  ListingTab,
  MaterialTab,
  PackageTab,
  ReviewTab,
} from '../ops/task-detail/DetailTabs';
import GateCard from '../ops/task-detail/GateCard';
import {
  AgentTables,
  BriefHistoryCard,
  CheckpointCard,
  OpportunityCards,
  ShopeeSnapshotCard,
  SupplierComparisonCard,
  TaskSourceCard,
} from '../ops/task-detail/OverviewPanels';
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

export default function TaskDetailPage() {
  const { message } = App.useApp();
  const { taskId = '' } = useParams();
  const navigate = useNavigate();
  const [task, setTask] = useState<Task>();
  const [stateResponse, setStateResponse] = useState<TaskStateResponse>();
  const [evidence, setEvidence] = useState<EvidenceItem[]>([]);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [materialReview, setMaterialReview] = useState<Record<string, any>>();
  const [materialAdvice, setMaterialAdvice] = useState<Array<Record<string, any>>>([]);
  const [materialAdviceSource, setMaterialAdviceSource] = useState('规则生成 · 人工确认');
  const [listingImages, setListingImages] = useState<any[]>([]);
  const [briefHistory, setBriefHistory] = useState<Array<Record<string, any>>>([]);
  const [advice, setAdvice] = useState<Record<string, any>>();
  const [gateAdvice, setGateAdvice] = useState<Record<string, any>>();
  const [loading, setLoading] = useState(false);
  const [selectedOpportunity, setSelectedOpportunity] = useState<string>();
  const [ignoreOpen, setIgnoreOpen] = useState(false);
  const [ignoreReason, setIgnoreReason] = useState('');
  const [briefOpen, setBriefOpen] = useState(false);
  const [briefForm] = Form.useForm();
  const briefSource = useRef<Record<string, any> | null>(null);
  const watchedPrice = Form.useWatch('target_price', briefForm);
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
      api.getBriefHistory(taskId).then(setBriefHistory).catch(() => setBriefHistory([]));
      api.getBriefAdvice(taskId).then(setAdvice).catch(() => setAdvice(undefined));
      api.getGateAdvice(taskId).then(setGateAdvice).catch(() => setGateAdvice(undefined));
      api
        .getTaskMaterials(taskId)
        .then((data) => {
          setMaterialReview(data?.review_summary);
          setListingImages(data?.listing_images || []);
          setMaterialAdvice(data?.advice?.items || []);
          setMaterialAdviceSource(
            data?.advice?.source === 'llm'
              ? `模型生成 · 已校验${data?.advice?.model ? `（${data.advice.model}）` : ''}`
              : '规则生成 · 人工确认',
          );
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
  const canExport = stateResponse?.can_export === true;

  useEffect(() => {
    setPackageText('');
  }, [taskId, draft?.content_revision, canExport]);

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

  const gateEvents = useMemo(
    () =>
      events
        .filter((event) => event.event_type.startsWith('GATE_'))
        .slice()
        .sort((a, b) => String(b.created_at).localeCompare(String(a.created_at))),
    [events],
  );
  const resumeCount = gateEvents.filter((event) => event.event_type === 'GATE_RESUMED').length;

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
        message.success('当前版本已通过人工终审');
      } else if (res.gate?.code === 'G3') {
        message.info('请先完成 G3 素材确认');
      } else if (res.gate?.code === 'G4') {
        message.info('重新审核完成，等待 G4 人工终审');
      } else {
        message.info('已恢复审核流程');
      }
      await load();
    } catch (error: any) {
      message.error(errorText(error, '重新审核失败'));
    }
  };

  const nextStep = (() => {
    if (!task) return null;
    if (
      task.status === 'REVIEW_STALE' ||
      values.review_status === 'STALE' ||
      (task.status === 'COMPLETED' && !canExport)
    ) {
      return {
        label: '重新审核内容',
        hint: `当前版本 r${values.content_revision ?? task.content_revision} 需完成审核流程后才能交付`,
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
      await resume('G4', 'APPROVE', { content_revision: values.content_revision });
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

  const downloadRunZip = (runId: string) => {
    downloadUrl(`/api/amazon/runs/${runId}/package.zip`)
      .then((filename) => message.success(`已保存：${filename}`))
      .catch((error) => message.error(errorText(error, '下载上架包失败')));
  };

  const openBriefEditor = (source?: Record<string, any>) => {
    briefSource.current = source || null;
    setBriefOpen(true);
  };

  // 弹窗首次挂载后再回填，避免 Form 尚未挂载时 setFieldsValue 丢失
  useEffect(() => {
    if (!briefOpen) return;
    const data = briefSource.current || brief;
    briefForm.setFieldsValue({
      target_price: data?.target_price,
      target_margin: data?.target_margin,
      core_selling_point: data?.core_selling_point,
      secondary_points: (data?.secondary_points || []).join('\n'),
      reason: '',
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [briefOpen]);

  const rollbackBrief = (record: Record<string, any>) => {
    openBriefEditor(record.after);
  };

  const applyAdvice = async (apply: Record<string, any>) => {
    if (apply?.supplier_id) {
      await switchSupplier(String(apply.supplier_id));
      return;
    }
    if (apply?.target_price) {
      try {
        await api.updateTaskBrief(taskId, {
          target_price: Number(apply.target_price),
          reason: '采用 Agent 建议',
        });
        message.success('已采用建议价，毛利已重算');
        await load();
      } catch (error: any) {
        message.error(errorText(error, '采用建议失败'));
      }
    }
  };

  const costTotal = ['product', 'shipping', 'commission', 'fba', 'ads', 'returns', 'tax'].reduce(
    (sum, key) => sum + Number(brief?.cost_breakdown?.[key] || 0),
    0,
  );
  const autoMargin =
    watchedPrice && costTotal ? (Number(watchedPrice) - costTotal) / Number(watchedPrice) : undefined;

  const saveBrief = async () => {
    try {
      const values = await briefForm.validateFields();
      const payload: Record<string, unknown> = {
        target_price: Number(values.target_price),
        core_selling_point: String(values.core_selling_point).trim(),
        secondary_points: String(values.secondary_points || '')
          .split('\n')
          .map((item) => item.trim())
          .filter(Boolean),
        reason: String(values.reason || '').trim(),
      };
      // 没手动改毛利时交给后端按成本表折算，避免价格与毛利率脱节
      if (briefForm.isFieldTouched('target_margin')) {
        payload.target_margin = Number(values.target_margin);
      }
      await api.updateTaskBrief(taskId, payload);
      message.success('方案已更新，确认后继续');
      setBriefOpen(false);
      await load();
    } catch (error: any) {
      if (error?.errorFields) return;
      message.error(errorText(error, '方案保存失败'));
    }
  };

  const switchSupplier = async (supplierId: string) => {
    try {
      await api.updateTaskBrief(taskId, {
        supplier_id: supplierId,
        reason: 'G2 切换供应商',
      });
      message.success('已切换供应商，成本与 MOQ 已重算');
      await load();
    } catch (error: any) {
      message.error(errorText(error, '切换供应商失败'));
    }
  };

  const applyGateAdvice = async (apply: Record<string, any>) => {
    if (apply?.opportunity_id) {
      await resume('G1', 'APPROVE', { opportunity_id: apply.opportunity_id });
    }
  };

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
      <GateCard
        status={stateResponse?.status}
        gate={gate}
        candidates={candidates}
        selectedOpportunity={selectedOpportunity}
        brief={brief}
        materialTaskId={values.material_task_id}
        report={report}
        onSelect={setSelectedOpportunity}
        onApprove={approve}
        onIgnore={() => setIgnoreOpen(true)}
        onRun={runTask}
        onEdit={openBriefEditor}
      />
      {gate === 'G2' ? (
        <AdviceCard
          brief={brief}
          comparison={values.supplier_comparison}
          advice={advice}
          onApply={applyAdvice}
        />
      ) : null}
      <GateAdviceCard advice={gateAdvice} onApply={applyGateAdvice} />
      <TaskSourceCard task={task} candidate={candidate} />
      {values.shopee_market ? <ShopeeSnapshotCard market={values.shopee_market} /> : null}
      <AgentTables
        events={events}
        taskStatus={stateResponse?.status}
        candidates={candidates}
        brief={brief}
        draft={draft}
        report={report}
        materialMatches={materials}
        materialTaskId={values.material_task_id}
      />
      <CheckpointCard
        taskId={taskId}
        gate={gate}
        status={stateResponse?.status}
        resumeCount={resumeCount}
        gateEvents={gateEvents}
        nextNodes={stateResponse?.next}
      />
      <OpportunityCards candidates={candidates} brief={brief} />
      <SupplierComparisonCard
        comparison={values.supplier_comparison}
        canSwitch={gate === 'G2'}
        onSwitch={switchSupplier}
      />
      <BriefHistoryCard
        history={briefHistory}
        canRollback={gate === 'G2'}
        onRollback={rollbackBrief}
      />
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
          <Space align="center" wrap>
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
        <Space wrap>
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
          <Button icon={<DownloadOutlined />} disabled={!canExport} onClick={() => exportPackage('json')}>
            JSON
          </Button>
          <Button icon={<DownloadOutlined />} disabled={!canExport} onClick={() => exportPackage('markdown')}>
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
            {
              key: 'listing',
              label: 'Listing',
              children: (
                <ListingTab
                  taskId={taskId}
                  draft={draft}
                  listingImages={listingImages}
                  report={report}
                  amazonRun={values.amazon_run}
                  stale={Boolean(values.compliance_report?.stale || task?.status === 'REVIEW_STALE')}
                  onRereview={rereview}
                  onDownloadZip={downloadRunZip}
                  onNavigate={navigate}
                />
              ),
            },
            {
              key: 'material',
              label: '素材',
              children: (
                <MaterialTab
                  materials={materials}
                  materialReview={materialReview}
                  advice={materialAdvice}
                  adviceSource={materialAdviceSource}
                  nodeStatus={materialNodeStatus}
                  onOpenMaterials={() => navigate(`/materials?task=${taskId}`)}
                  onRegenerate={regenerate}
                />
              ),
            },
            { key: 'review', label: '审核', children: <ReviewTab taskId={taskId} report={report} issues={issues} /> },
            { key: 'trace', label: 'Agent 轨迹', children: <TracePanel events={events} /> },
            { key: 'evidence', label: '证据与事件', children: <EvidenceTab evidence={evidence} events={events} /> },
            {
              key: 'package',
              label: '内容包',
              children: canExport ? (
                <PackageTab
                  text={packageText}
                  format={packageFormat}
                  onLoad={exportPackage}
                  onDownload={downloadPackage}
                />
              ) : <Alert type="info" message="当前 Listing 版本通过 G4 人工终审后才能导出内容包" />,
            },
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
          await resume('G4', 'IGNORE', { content_revision: values.content_revision }, ignoreReason);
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

      <Modal
        title="编辑产品方案（G2）"
        open={briefOpen}
        forceRender
        onCancel={() => setBriefOpen(false)}
        onOk={saveBrief}
        okText="保存"
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="保存只改方案本身；G2 仍要点「确认方案」才会继续跑 Listing。"
        />
        <Form form={briefForm} layout="vertical">
          <Space style={{ display: 'flex' }} align="start">
            <Form.Item name="target_price" label="目标价" rules={[{ required: true }]}>
              <InputNumber min={0.01} step={0.5} style={{ width: 140 }} />
            </Form.Item>
            <Form.Item name="target_margin" label="目标毛利（0-1）" rules={[{ required: true }]}>
              <InputNumber min={0} max={1} step={0.01} style={{ width: 160 }} />
            </Form.Item>
          </Space>
          {autoMargin !== undefined ? (
            <div style={{ marginTop: -8, marginBottom: 12 }}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                按当前成本表折算毛利率 {(autoMargin * 100).toFixed(1)}%；不手动改毛利时保存会自动采用。
              </Text>
            </div>
          ) : null}
          <Form.Item name="core_selling_point" label="主卖点" rules={[{ required: true }]}>
            <Input.TextArea rows={2} />
          </Form.Item>
          <Form.Item
            name="secondary_points"
            label="副卖点（一行一条，3-5 条）"
            rules={[{ required: true }]}
          >
            <Input.TextArea rows={5} />
          </Form.Item>
          <Form.Item name="reason" label="修改原因（写入任务事件）">
            <Input placeholder="例如：目标价按竞品中位价上调 5 美元" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
