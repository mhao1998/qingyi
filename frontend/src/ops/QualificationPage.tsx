import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  DownloadOutlined,
  ExportOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
} from '@ant-design/icons';
import {
  Alert,
  App,
  Button,
  Card,
  Descriptions,
  Empty,
  Input,
  Modal,
  Space,
  Tag,
  Typography,
} from 'antd';
import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { errorText } from '../error-text';
import { useProduct } from '../product-context';
import { money, PageHead, ProductThumb, siteName, StatGrid, StatusTag } from './ui';
import './ops.css';

function stageLabel(status: string) {
  return status === 'pass' ? '通过' : status === 'fail' ? '阻断' : '待补';
}

function stageColor(status: string) {
  return status === 'pass' ? 'green' : status === 'fail' ? 'red' : 'gold';
}

/** 后端 decision 行的形状是 { decision: 'approved' | 'rejected', ... } */
function decisionOf(detail: any): 'approved' | 'rejected' | null {
  const value = detail?.decision?.decision;
  return value === 'approved' || value === 'rejected' ? value : null;
}

function overallLabel(detail: any) {
  const decision = decisionOf(detail);
  if (decision === 'approved') return '已通过';
  if (decision === 'rejected') return '已驳回';
  if (detail?.overall === 'pass') return '可上架';
  if (detail?.overall === 'fail') return '不合格';
  return '待补';
}

function queueLabel(row: any) {
  if (row?.decision === 'approved') return '已通过';
  if (row?.decision === 'rejected') return '已驳回';
  if (row?.failCount) return '不合格';
  return '待补';
}

export default function QualificationPage() {
  const { message } = App.useApp();
  const { product, setProduct } = useProduct();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const requested = params.get('product');
  const [queue, setQueue] = useState<any[]>([]);
  const [detail, setDetail] = useState<any>(null);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [decisionKind, setDecisionKind] = useState<'approve' | 'reject' | null>(null);
  const [reason, setReason] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [running, setRunning] = useState(false);
  const [loading, setLoading] = useState(true);
  const [promoting, setPromoting] = useState(false);
  const [scorecard, setScorecard] = useState<any>(null);

  const loadQueue = async () => {
    const data = await api.listQualificationQueue();
    const rows = data.queue || [];
    if (requested && !rows.some((row: any) => row.candidate_id === requested)) {
      rows.unshift({
        candidate_id: requested,
        source: '深链进入',
        queued_at: '',
        decision: null,
        overall: 'pending',
        pendingCount: 0,
        failCount: 0,
        stage_status: {},
        task: null,
        product: null,
      });
    }
    setQueue(rows);
    return rows;
  };

  const loadDetail = async (candidateId: string) => {
    const next = await api.getQualification(candidateId);
    setDetail(next);
    setQueue((rows) =>
      rows.map((row) =>
        row.candidate_id === candidateId
          ? {
              ...row,
              product: next.product,
              overall: next.overall,
              pendingCount: next.pendingCount,
              failCount: next.failCount,
              stage_status: Object.fromEntries(
                next.stages.map((stage: any) => [stage.key, stage.status]),
              ),
              task: next.task,
            }
          : row,
      ),
    );
    return next;
  };

  const refresh = async (preferred?: string) => {
    try {
      const rows = await loadQueue();
      const nextId =
        preferred ||
        (activeId && rows.some((row: any) => row.candidate_id === activeId) ? activeId : null) ||
        (requested && rows.some((row: any) => row.candidate_id === requested) ? requested : null) ||
        rows[0]?.candidate_id ||
        null;
      setActiveId(nextId);
      if (nextId) {
        await loadDetail(nextId);
      } else {
        setDetail(null);
      }
    } catch (error: any) {
      message.error(errorText(error, '加载准入队列失败'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void refresh(requested || undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!activeId) {
      setScorecard(null);
      return;
    }
    api
      .getCandidateScorecard(activeId)
      .then(setScorecard)
      .catch(() => setScorecard(null));
  }, [activeId]);

  const selectRow = async (candidateId: string) => {
    setActiveId(candidateId);
    setRunning(true);
    try {
      await loadDetail(candidateId);
    } catch (error: any) {
      setDetail(null);
      message.error(errorText(error, '加载判定明细失败'));
    } finally {
      setRunning(false);
    }
  };

  const stats = useMemo(() => {
    return {
      total: queue.length,
      pending: queue.filter((row: any) => !row.decision && !row.failCount).length,
      fail: queue.filter((row: any) => row.decision === 'rejected' || (!row.decision && row.failCount > 0)).length,
      pass: queue.filter((row: any) => row.decision === 'approved').length,
    };
  }, [queue]);

  const runCheck = async () => {
    if (!activeId) return;
    setRunning(true);
    try {
      const next = await api.runQualification(activeId);
      setDetail(next);
      await loadQueue();
      message.success(next.overall === 'pass' ? '三关检测通过，可以确认上架' : `检测完成：${next.failCount} 个阻断，${next.pendingCount} 项待补`);
    } catch (error: any) {
      message.error(errorText(error, '重新检测失败'));
    } finally {
      setRunning(false);
    }
  };

  const submitDecision = async () => {
    if (!activeId || !decisionKind) return;
    if (decisionKind === 'reject' && !reason.trim()) {
      message.warning('请填写驳回原因');
      return;
    }
    setSubmitting(true);
    try {
      await api.submitQualificationDecision(
        activeId,
        decisionKind === 'approve' ? 'approved' : 'rejected',
        reason.trim(),
      );
      setDecisionKind(null);
      setReason('');
      await refresh(activeId);
      if (decisionKind === 'approve' && product && product.candidateId === activeId) {
        setProduct({ ...product, stage: 'qualified' });
      }
      message.success(decisionKind === 'approve' ? '已确认合格，可以创建任务进入生产' : '已驳回，商品退回修改');
    } catch (error: any) {
      message.error(errorText(error, '提交判定失败'));
    } finally {
      setSubmitting(false);
    }
  };

  const resetDecision = () => {
    if (!activeId) return;
    Modal.confirm({
      title: '撤销判定',
      content: '撤销后商品回到待判定状态，需要重新完成三关检测与人工确认。',
      okText: '确认撤销',
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await api.resetQualificationDecision(activeId);
          await refresh(activeId);
          message.success('已撤销判定');
        } catch (error: any) {
          message.error(errorText(error, '撤销判定失败'));
        }
      },
    });
  };

  const removeFromQueue = () => {
    if (!activeId) return;
    Modal.confirm({
      title: '移出准入队列',
      content: '只移除待办，不影响已经产生的判定结论与任务。',
      okText: '移出队列',
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await api.dequeueCandidate(activeId);
          setDetail(null);
          setActiveId(null);
          await refresh();
          message.success('已移出准入队列');
        } catch (error: any) {
          message.error(errorText(error, '移出队列失败'));
        }
      },
    });
  };

  const promote = async () => {
    if (!activeId) return;
    setPromoting(true);
    try {
      const task = await api.promoteCandidate(activeId);
      setProduct({
        candidateId: activeId,
        taskId: task.id,
        name: detail?.product?.title || task.product_name || task.id,
        site: task.site,
        category: task.category,
        stage: 'task',
      });
      message.success('已创建任务，进入内容与素材生产');
      navigate(`/tasks/${task.id}`);
    } catch (error: any) {
      message.error(errorText(error, '创建任务失败'));
    } finally {
      setPromoting(false);
    }
  };

  const exportReport = () => {
    if (!detail) return;
    const row = detail.product;
    const lines: string[] = [];
    lines.push(`# 合格判定报告 · ${row.title}`);
    lines.push('');
    lines.push(`> 导出时间：${new Date().toLocaleString('zh-CN')} · 数据来源：${row.source || 'qingyi'} · 抓取时间：${row.fetched_at || '—'}`);
    lines.push('');
    lines.push('## 一、商品信息');
    lines.push('');
    lines.push('| 项目 | 内容 |');
    lines.push('|---|---|');
    lines.push(`| 商品 | ${row.title} |`);
    lines.push(`| 商品 ID | ${row.id} / ${row.itemid} |`);
    lines.push(`| 站点 / 类目 | ${siteName(row.site)} · ${row.category} |`);
    lines.push(`| 价格 / 月销 | ${money(row.price, row.currency)} / ${row.monthly_sales == null ? '未采集' : row.monthly_sales.toLocaleString()} |`);
    lines.push(`| 准入分 | ${row.admission} |`);
    lines.push(`| 关联任务 | ${detail.task ? `${detail.task.id}（${detail.task.status} / ${detail.task.current_node}）` : '未建任务'} |`);
    lines.push('');
    lines.push('## 二、判定结论');
    lines.push('');
    lines.push(`- **结论**：${overallLabel(detail)}`);
    lines.push(`- **合规分**：${detail.score} / 100`);
    lines.push(`- **待补项**：${detail.pendingCount}`);
    lines.push(`- **阻断项**：${detail.failCount}`);
    const decision = decisionOf(detail);
    lines.push(`- **人工判定**：${decision === 'approved' ? '通过' : decision === 'rejected' ? '驳回' : '尚未确认'}${detail.decision?.operator ? `（${detail.decision.operator}）` : ''}`);
    lines.push('');
    lines.push('## 三、三关明细');
    detail.stages.forEach((stage: any) => {
      lines.push('');
      lines.push(`### ${stage.index} ${stage.name}（${stageLabel(stage.status)}）`);
      lines.push('');
      lines.push(`> 数据来源：${stage.source || '—'}`);
      lines.push('');
      lines.push('| 检查项 | 要求 | 实际 | 结果 | 证据来源 |');
      lines.push('|---|---|---|---|---|');
      stage.checks.forEach((check: any) => {
        lines.push(`| ${check.name} | ${check.req} | ${check.actual} | ${stageLabel(check.status)} | ${check.source} |`);
      });
    });
    lines.push('');
    lines.push('## 四、说明');
    lines.push('');
    lines.push('- 三关顺序：选品准入 → 素材合格 → 上架合规；任何阻断项未修复不得上架。');
    lines.push('- 素材关读任务的素材人工确认结论；上架关读任务最新 Listing 草稿。');
    lines.push('- AI 生成素材默认待人工核验。');

    const blob = new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = `yf-qualification-${row.id}-${Date.now()}.md`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(link.href);
    message.success('Markdown 判定报告已导出');
  };

  const decision = decisionOf(detail);
  const blocked = Number(detail?.failCount || 0) > 0;
  const pendingCount = Number(detail?.pendingCount || 0);

  return (
    <div className="ops-page">
      <PageHead
        eyebrow="QUALIFICATION GATE"
        title="合格判定中心"
        sub="三关读真实链路：候选池 → 任务素材 → Listing 草稿；待补项不假装通过，阻断项一律拦截。"
        actions={
          <>
            <Button icon={<DownloadOutlined />} onClick={exportReport} disabled={!detail}>导出报告（MD）</Button>
            <Button icon={<ReloadOutlined />} onClick={() => { void refresh(activeId || undefined); message.success('队列已刷新'); }}>刷新队列</Button>
          </>
        }
      />

      <StatGrid
        items={[
          { label: '队列商品', value: stats.total, suffix: '个', meta: '选品提交准入的商品' },
          { label: '待判定', value: stats.pending, suffix: '个', meta: '无阻断，尚未人工确认' },
          { label: '不合格', value: stats.fail, suffix: '个', meta: '被准入或合规硬规则拦截' },
          { label: '已通过', value: stats.pass, suffix: '个', meta: '人工确认后可建任务' },
        ]}
      />

      <div style={{ display: 'grid', gridTemplateColumns: '300px minmax(0, 1fr)', gap: 14, alignItems: 'start' }}>
        <Card title="准入队列" size="small" extra={<Tag>{queue.length} 个</Tag>} loading={loading}>
          {queue.length ? queue.map((row: any) => {
            const passedStages = Object.values(row.stage_status || {}).filter((status) => status === 'pass').length;
            return (
              <div
                key={row.candidate_id}
                className={`ops-queue-item ${row.candidate_id === activeId ? 'is-active' : ''}`}
                onClick={() => { void selectRow(row.candidate_id); }}
              >
                <ProductThumb item={row.product || { art: 'box', tone: 'clay', title: row.candidate_id }} size={38} />
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontSize: 12, fontWeight: 600, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                    {row.product?.title || row.candidate_id}
                  </div>
                  <div style={{ fontSize: 10.5, color: '#8a948e' }}>
                    {row.product ? `${row.product.site} · ${row.product.category} · ` : ''}{queueLabel(row)}
                    {row.task ? ' · 已建任务' : ''}
                  </div>
                </div>
                <div style={{ textAlign: 'right' }}>
                  <div style={{ display: 'flex', gap: 3, justifyContent: 'flex-end' }}>
                    {['selection', 'material', 'listing'].map((key) => {
                      const status = row.stage_status?.[key];
                      return (
                        <span
                          key={key}
                          style={{
                            width: 6,
                            height: 6,
                            borderRadius: '50%',
                            background: status === 'pass' ? '#1f7a5c' : status === 'fail' ? '#b23b3b' : '#b7791f',
                          }}
                        />
                      );
                    })}
                  </div>
                  <div className="ops-mono" style={{ marginTop: 3 }}>{passedStages}/3</div>
                </div>
              </div>
            );
          }) : <Empty description="队列为空，去选品页提交准入" />}
        </Card>

        <Card
          title={detail ? detail.product.title : '选择一个商品查看判定'}
          extra={detail ? <StatusTag status={overallLabel(detail)} /> : null}
          loading={running}
        >
          {!detail ? (
            <Empty description="左侧队列展示已提交准入的商品；也可以从选品页带 candidate 链接进入" />
          ) : (
            <>
              <div style={{ display: 'flex', gap: 12, marginBottom: 14 }}>
                <ProductThumb item={detail.product} size={64} />
                <div>
                  <Typography.Text type="secondary">
                    {detail.product.site} · {detail.product.category} · {money(detail.product.price, detail.product.currency)} · 月销 {detail.product.monthly_sales == null ? '未采集' : detail.product.monthly_sales.toLocaleString()} · 准入分 {detail.product.admission}
                  </Typography.Text>
                  <div style={{ marginTop: 5 }}>
                    <Tag color="blue">{siteName(detail.product.site)}</Tag>
                    <Tag>{detail.product.itemid}</Tag>
                    <Tag color="purple">合规分 {detail.score}</Tag>
                    {detail.task ? (
                      <Tag color="geekblue">
                        <Link to={`/tasks/${detail.task.id}`}>任务 {detail.task.id}</Link>
                        <span style={{ color: '#8a948e' }}> · {detail.task.status}</span>
                      </Tag>
                    ) : (
                      <Tag>未建任务</Tag>
                    )}
                  </div>
                </div>
              </div>

              <Alert
                type={decision === 'approved' ? 'success' : decision === 'rejected' || blocked ? 'error' : 'warning'}
                showIcon
                icon={decision === 'approved' ? <CheckCircleOutlined /> : blocked ? <CloseCircleOutlined /> : <SafetyCertificateOutlined />}
                message={
                  decision === 'approved'
                    ? '已通过，可建任务进入生产'
                    : decision === 'rejected'
                      ? '已驳回'
                      : blocked
                        ? `存在 ${detail.failCount} 个阻断项，不能通过`
                        : pendingCount
                          ? `无阻断，但还有 ${pendingCount} 项待补（可带条件通过）`
                          : '三关全部通过'
                }
                description={
                  detail.decision?.reason
                  || (blocked
                    ? '按检查项修改后重新检测'
                    : pendingCount
                      ? '待补项多为未采集的市场数据或尚未确认的素材；带条件通过会在判定说明里留痕'
                      : '可以确认合格并创建任务')
                }
                style={{ marginBottom: 14 }}
              />

              {scorecard ? (
                <Card
                  size="small"
                  title="七维选品评分卡"
                  extra={
                    <Space>
                      <Tag color={scorecard.action === 'GO' ? 'green' : scorecard.action === 'NO_GO' ? 'red' : 'gold'}>
                        {scorecard.action_label}
                      </Tag>
                      <Tag>加权 {scorecard.weighted_score}</Tag>
                    </Space>
                  }
                  style={{ marginBottom: 14 }}
                >
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', gap: 8 }}>
                    {scorecard.dimensions.map((dim: any) => {
                      const tone =
                        dim.status === 'pass'
                          ? { bg: '#e7f3ee', color: '#1f7a5c' }
                          : dim.status === 'fail'
                            ? { bg: '#f9e9e7', color: '#b23b3b' }
                            : { bg: '#fbf1de', color: '#b7791f' };
                      return (
                        <div
                          key={dim.key}
                          style={{ border: '1px solid #eeeae0', borderRadius: 9, padding: '8px 10px', background: tone.bg }}
                        >
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <strong style={{ fontSize: 12, color: '#1b2521' }}>{dim.name}</strong>
                            <span style={{ fontFamily: 'Bahnschrift, sans-serif', fontWeight: 700, color: tone.color }}>
                              {dim.score ?? '—'}
                            </span>
                          </div>
                          <div style={{ fontSize: 11, color: '#5c6862', marginTop: 3 }}>{dim.value}</div>
                          <div style={{ fontSize: 10, color: '#8a948e', marginTop: 2 }}>
                            {dim.status === 'pending' ? '待补：' : ''}
                            {dim.note || dim.source}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                  <div style={{ marginTop: 8, fontSize: 11, color: '#8a948e' }}>
                    权重按可用维度归一化；待补维度不强行打分。综合分 {scorecard.weighted_score}，可用权重{' '}
                    {Math.round(Number(scorecard.available_weight) * 100)}%。
                  </div>
                </Card>
              ) : null}

              {detail.stages.map((stage: any) => (
                <Card
                  key={stage.key}
                  className="ops-stage-card"
                  size="small"
                  title={<Space><Tag color="default">{stage.index}</Tag>{stage.name}</Space>}
                  extra={
                    <Space size={4}>
                      <Tag color={stage.source?.startsWith('任务') ? 'geekblue' : 'default'}>{stage.source}</Tag>
                      <StatusTag status={stageLabel(stage.status)} />
                    </Space>
                  }
                >
                  <div style={{ fontSize: 11, color: '#8a948e', marginBottom: 6 }}>{stage.desc}</div>
                  {stage.checks.map((check: any) => (
                    <div className="ops-check-row" key={check.name}>
                      <Tag color={stageColor(check.status)} style={{ width: 18, padding: 0, textAlign: 'center' }}>
                        {check.status === 'pass' ? '✓' : check.status === 'fail' ? '×' : '…'}
                      </Tag>
                      <span style={{ fontWeight: 600 }}>{check.name}</span>
                      <span className="req" style={{ color: '#8a948e' }}>{check.req}</span>
                      <span className="actual ops-mono">{check.actual}</span>
                      <Tag>{check.source}</Tag>
                    </div>
                  ))}
                </Card>
              ))}

              <Descriptions size="small" column={2} style={{ marginTop: 4 }}>
                <Descriptions.Item label="提交时间">{queue.find((row: any) => row.candidate_id === activeId)?.queued_at || '—'}</Descriptions.Item>
                <Descriptions.Item label="提交来源">{queue.find((row: any) => row.candidate_id === activeId)?.source || '—'}</Descriptions.Item>
                <Descriptions.Item label="检测时间">{detail.generated_at || '—'}</Descriptions.Item>
                <Descriptions.Item label="判定人">{detail.decision?.operator || '—'}</Descriptions.Item>
              </Descriptions>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 10 }}>
                <Button onClick={removeFromQueue}>移出队列</Button>
                <Button loading={running} onClick={runCheck}>重新检测</Button>
                {detail.decision ? <Button danger onClick={resetDecision}>撤销判定</Button> : null}
                <Button danger onClick={() => { setReason(''); setDecisionKind('reject'); }}>驳回</Button>
                {decision === 'approved' ? (
                  detail.task ? (
                    <Button type="primary" icon={<ExportOutlined />} onClick={() => navigate(`/tasks/${detail.task.id}`)}>
                      查看任务
                    </Button>
                  ) : (
                    <Button type="primary" loading={promoting} onClick={promote}>创建任务并进入生产</Button>
                  )
                ) : (
                  <Button
                    type="primary"
                    disabled={blocked}
                    onClick={() => {
                      setReason(pendingCount ? `带条件通过：仍有 ${pendingCount} 项待补，进入生产后补齐` : '三关全部通过，素材与合规无阻断项');
                      setDecisionKind('approve');
                    }}
                  >
                    {pendingCount ? '带条件通过' : '确认合格'}
                  </Button>
                )}
              </div>
            </>
          )}
        </Card>
      </div>

      <Modal
        title={decisionKind === 'approve' ? '确认合格' : '驳回商品'}
        open={!!decisionKind}
        onCancel={() => setDecisionKind(null)}
        onOk={submitDecision}
        confirmLoading={submitting}
        okText={decisionKind === 'approve' ? '确认通过' : '确认驳回'}
        okButtonProps={{ danger: decisionKind === 'reject', loading: submitting }}
      >
        <div style={{ marginBottom: 10, color: '#5c6862' }}>
          {detail?.product.title}
        </div>
        {decisionKind === 'approve' && pendingCount ? (
          <Alert
            type="warning"
            showIcon
            style={{ marginBottom: 10 }}
            message={`${pendingCount} 项待补`}
            description="通过后会在判定说明里留痕，创建任务后仍需在素材库与 Listing 环节补齐。"
          />
        ) : null}
        <Input.TextArea
          rows={4}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          placeholder={decisionKind === 'approve' ? '判定说明' : '驳回原因（必填）'}
        />
      </Modal>
    </div>
  );
}
