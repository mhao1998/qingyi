import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  DownloadOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
} from '@ant-design/icons';
import {
  Alert,
  Button,
  Card,
  Descriptions,
  Empty,
  Input,
  Modal,
  Space,
  Tag,
  Typography,
  message,
} from 'antd';
import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { useProduct } from '../product-context';
import { money, PageHead, ProductThumb, siteName, StatGrid, StatusTag } from './ui';
import './ops.css';

const DATA = window.YF_DATA;
const STORE = window.YF_STORE;
const API = window.YF_API;

function stageLabel(status: string) {
  return status === 'pass' ? '通过' : status === 'fail' ? '阻断' : '待补';
}

function stageColor(status: string) {
  return status === 'pass' ? 'green' : status === 'fail' ? 'red' : 'gold';
}

function overallLabel(detail: any) {
  if (detail?.decision?.status === 'approved') return '已通过';
  if (detail?.decision?.status === 'rejected') return '已驳回';
  if (detail?.overall === 'pass') return '可上架';
  if (detail?.overall === 'fail') return '不合格';
  return '待补';
}

export default function QualificationPage() {
  const { product, setProduct } = useProduct();
  const [params] = useSearchParams();
  const requested = params.get('product');
  const [queue, setQueue] = useState<any[]>([]);
  const [details, setDetails] = useState<Record<string, any>>({});
  const [activeId, setActiveId] = useState<string | null>(null);
  const [decisionKind, setDecisionKind] = useState<'approve' | 'reject' | null>(null);
  const [reason, setReason] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [running, setRunning] = useState(false);

  const refresh = async (keepActive = true) => {
    const realMode = (window.YF_DATA.realProducts || []).length > 0;
    const isReal = (product: any) => !realMode || product?.source === 'Priceza' || (window.YF_DATA.realProducts || []).some((item: any) => item.id === product?.id);
    let rows = STORE.getQueue().map((entry: any) => {
      const product = STORE.getProduct(entry.productId);
      return product ? { entry, product } : null;
    }).filter(Boolean).filter((row: any) => isReal(row.product));

    // 真实模式下，mock 队列会被过滤掉；没有候选时用 Priceza 候选做示例队列，避免空白页
    if (realMode && rows.length === 0) {
      const realProducts = (window.YF_DATA.realProducts || []).slice(0, 3);
      STORE.enqueue(realProducts.map((product: any) => product.id));
      rows = realProducts.map((product: any) => ({
        entry: { productId: product.id, at: '示例候选', source: 'Priceza' },
        product,
      }));
    }

    if (requested && !rows.some((row: any) => row.product.id === requested)) {
      const product = STORE.getProduct(requested);
      if (product && isReal(product)) {
        rows.unshift({ entry: { productId: requested, at: '从外部链接进入', source: '深链' }, product });
      }
    }

    const pairs = await Promise.all(rows.map(async (row: any) => {
      try {
        return [row.product.id, await API.computeQualification(row.product.id)] as const;
      } catch (error) {
        console.warn('qualification failed', row.product.id, error);
        return [row.product.id, null] as const;
      }
    }));
    const nextDetails: Record<string, any> = {};
    pairs.forEach(([id, detail]) => { if (detail) nextDetails[id] = detail; });
    setQueue(rows);
    setDetails(nextDetails);
    setActiveId((current) => {
      if (keepActive && current && nextDetails[current]) return current;
      if (requested && nextDetails[requested]) return requested;
      return rows[0]?.product.id || null;
    });
  };

  useEffect(() => {
    void refresh(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const detail = activeId ? details[activeId] : null;
  const item = queue.find((row: any) => row.product.id === activeId);
  const [scorecard, setScorecard] = useState<any>(null);

  useEffect(() => {
    if (!activeId) {
      setScorecard(null);
      return;
    }
    api.getCandidateScorecard(activeId)
      .then(setScorecard)
      .catch(() => setScorecard(null));
  }, [activeId]);

  const stats = useMemo(() => {
    const rows = queue.map((row: any) => details[row.product.id]).filter(Boolean);
    return {
      total: rows.length,
      pending: rows.filter((row: any) => !row.decision).length,
      fail: rows.filter((row: any) => row.decision?.status === 'rejected' || (!row.decision && row.overall === 'fail')).length,
      pass: rows.filter((row: any) => row.decision?.status === 'approved').length,
    };
  }, [queue, details]);

  const runCheck = async () => {
    if (!activeId) return;
    setRunning(true);
    const next = await API.runQualification(activeId);
    setDetails((prev) => ({ ...prev, [activeId]: next }));
    setRunning(false);
    message.success(next.overall === 'pass' ? '三关检测通过，可以确认上架' : `检测完成：${next.failCount} 个阻断，${next.pendingCount} 项待补`);
  };

  const submitDecision = async () => {
    if (!activeId || !decisionKind) return;
    if (decisionKind === 'reject' && !reason.trim()) {
      message.warning('请填写驳回原因');
      return;
    }
    setSubmitting(true);
    await API.submitDecision(activeId, decisionKind === 'approve' ? 'approved' : 'rejected', reason.trim());
    setSubmitting(false);
    setDecisionKind(null);
    setReason('');
    await refresh();
    if (decisionKind === 'approve' && product && product.candidateId === activeId) {
      setProduct({ ...product, stage: 'qualified' });
    }
    message.success(decisionKind === 'approve' ? '已确认合格，商品可上架' : '已驳回，商品退回修改');
  };

  const resetDecision = () => {
    if (!activeId) return;
    Modal.confirm({
      title: '撤销判定',
      content: '撤销后商品回到待判定状态，需要重新完成三关检测与人工确认。',
      okText: '确认撤销',
      okButtonProps: { danger: true },
      onOk: async () => {
        await API.resetDecision(activeId);
        await refresh();
        message.success('已撤销判定');
      },
    });
  };

  const exportReport = () => {
    if (!detail) return;
    const product = detail.product;
    const lines: string[] = [];
    lines.push(`# 合格判定报告 · ${product.title}`);
    lines.push('');
    lines.push(`> 导出时间：${new Date().toLocaleString('zh-CN')} · 数据来源：${product.source || 'qingyi'} · 抓取时间：${product.fetched_at || '—'}`);
    lines.push('');
    lines.push('## 一、商品信息');
    lines.push('');
    lines.push('| 项目 | 内容 |');
    lines.push('|---|---|');
    lines.push(`| 商品 | ${product.title} |`);
    lines.push(`| 商品 ID | ${product.id} / ${product.itemid} |`);
    lines.push(`| 站点 / 类目 | ${siteName(product.site)} · ${product.category} |`);
    lines.push(`| 价格 / 月销 | ${money(product.price, product.currency)} / ${product.monthly_sales == null ? '未采集' : product.monthly_sales.toLocaleString()} |`);
    lines.push(`| 准入分 | ${product.admission} |`);
    lines.push('');
    lines.push('## 二、判定结论');
    lines.push('');
    lines.push(`- **结论**：${overallLabel(detail)}`);
    lines.push(`- **合规分**：${detail.score} / 100`);
    lines.push(`- **待补项**：${detail.pendingCount}`);
    lines.push(`- **阻断项**：${detail.failCount}`);
    lines.push(`- **人工判定**：${detail.decision ? (detail.decision.status === 'approved' ? '通过' : '驳回') : '尚未确认'}`);
    lines.push('');
    lines.push('## 三、三关明细');
    detail.stages.forEach((stage: any) => {
      lines.push('');
      lines.push(`### ${stage.index} ${stage.name}（${stageLabel(stage.status)}）`);
      lines.push('');
      lines.push('| 检查项 | 要求 | 实际 | 结果 | 证据来源 |');
      lines.push('|---|---|---|---|---|');
      stage.checks.forEach((check: any) => {
        lines.push(`| ${check.name} | ${check.req} | ${check.actual} | ${check.status === 'pass' ? '通过' : check.status === 'fail' ? '阻断' : '待补'} | ${check.source} |`);
      });
    });
    lines.push('');
    lines.push('## 四、说明');
    lines.push('');
    lines.push('- 三关顺序：选品准入 → 素材合格 → 上架合规；任何阻断项未修复不得上架。');
    lines.push('- 素材来源与核验状态见判定明细；AI 生成素材默认待人工核验。');

    const blob = new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = `yf-qualification-${product.id}-${Date.now()}.md`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(link.href);
    message.success('Markdown 判定报告已导出');
  };

  return (
    <div className="ops-page">
      <PageHead
        eyebrow="QUALIFICATION GATE"
        title="合格判定中心"
        sub="选品评分与准入明细：有数据就真算，未采集的维度标「待补」。"
        actions={
          <>
            <Button icon={<DownloadOutlined />} onClick={exportReport} disabled={!detail}>导出报告（MD）</Button>
            <Button icon={<ReloadOutlined />} onClick={() => { refresh(); message.success('队列已刷新'); }}>刷新队列</Button>
          </>
        }
      />

      <StatGrid
        items={[
          { label: '队列商品', value: stats.total, suffix: '个', meta: '来自选品池与深链' },
          { label: '待判定', value: stats.pending, suffix: '个', meta: '尚未人工确认' },
          { label: '不合格', value: stats.fail, suffix: '个', meta: '被准入或合规硬规则拦截' },
          { label: '已通过', value: stats.pass, suffix: '个', meta: '三关通过并人工确认' },
        ]}
      />

      <div style={{ display: 'grid', gridTemplateColumns: '300px minmax(0, 1fr)', gap: 14, alignItems: 'start' }}>
        <Card title="准入队列" size="small" extra={<Tag>{queue.length} 个</Tag>}>
          {queue.length ? queue.map((row: any) => {
            const rowDetail = details[row.product.id];
            const passedStages = rowDetail?.stages?.filter((stage: any) => stage.status === 'pass').length || 0;
            return (
              <div
                key={row.product.id}
                className={`ops-queue-item ${row.product.id === activeId ? 'is-active' : ''}`}
                onClick={() => setActiveId(row.product.id)}
              >
                <ProductThumb item={row.product} size={38} />
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontSize: 12, fontWeight: 600, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                    {row.product.title}
                  </div>
                  <div style={{ fontSize: 10.5, color: '#8a948e' }}>
                    {row.product.site} · {row.product.category} · {overallLabel(rowDetail)}
                  </div>
                </div>
                <div style={{ textAlign: 'right' }}>
                  <div style={{ display: 'flex', gap: 3, justifyContent: 'flex-end' }}>
                    {rowDetail?.stages?.map((stage: any) => (
                      <span key={stage.key} style={{ width: 6, height: 6, borderRadius: '50%', background: stage.status === 'pass' ? '#1f7a5c' : stage.status === 'fail' ? '#b23b3b' : '#b7791f' }} />
                    ))}
                  </div>
                  <div className="ops-mono" style={{ marginTop: 3 }}>{passedStages}/3</div>
                </div>
              </div>
            );
          }) : <Empty description="队列为空" />}
        </Card>

        <Card
          title={detail ? detail.product.title : '选择一个商品查看判定'}
          extra={detail ? <StatusTag status={overallLabel(detail)} /> : null}
          loading={running}
        >
          {!detail ? (
            <Empty description="左侧队列展示所有已提交准入的商品" />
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
                  </div>
                </div>
              </div>

              <Alert
                type={detail.decision?.status === 'approved' ? 'success' : detail.decision?.status === 'rejected' || detail.overall === 'fail' ? 'error' : 'warning'}
                showIcon
                icon={detail.decision?.status === 'approved' ? <CheckCircleOutlined /> : detail.overall === 'fail' ? <CloseCircleOutlined /> : <SafetyCertificateOutlined />}
                message={
                  detail.decision?.status === 'approved'
                    ? '已通过，可上架'
                    : detail.decision?.status === 'rejected'
                      ? '已驳回'
                      : detail.overall === 'pass'
                        ? '三关全部通过'
                        : detail.overall === 'fail'
                          ? `存在 ${detail.failCount} 个阻断项`
                          : `待补 ${detail.pendingCount} 项`
                }
                description={detail.decision?.reason || (detail.overall === 'pass' ? '可以确认合格并进入上架流程' : '按检查项修改后重新检测')}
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
                  extra={<StatusTag status={stageLabel(stage.status)} />}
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
                <Descriptions.Item label="提交时间">{item?.entry?.at || '—'}</Descriptions.Item>
                <Descriptions.Item label="提交来源">{item?.entry?.source || '—'}</Descriptions.Item>
              </Descriptions>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 10 }}>
                <Button loading={running} onClick={runCheck}>重新检测</Button>
                {detail.decision ? <Button danger onClick={resetDecision}>撤销判定</Button> : null}
                <Button danger onClick={() => { setReason(''); setDecisionKind('reject'); }}>驳回</Button>
                <Button
                  type="primary"
                  disabled={!!detail.decision || detail.overall !== 'pass'}
                  onClick={() => { setReason('三关全部通过，素材与合规无阻断项'); setDecisionKind('approve'); }}
                >
                  确认合格并上架
                </Button>
              </div>
            </>
          )}
        </Card>
      </div>

      <Modal
        title={decisionKind === 'approve' ? '确认合格并上架' : '驳回商品'}
        open={!!decisionKind}
        onCancel={() => setDecisionKind(null)}
        onOk={submitDecision}
        okText={decisionKind === 'approve' ? '确认通过' : '确认驳回'}
        okButtonProps={{ danger: decisionKind === 'reject', loading: submitting }}
      >
        <div style={{ marginBottom: 10, color: '#5c6862' }}>
          {detail?.product.title}
        </div>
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
