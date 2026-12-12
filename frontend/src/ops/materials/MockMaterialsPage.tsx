import {
  CheckOutlined,
  CloseOutlined,
  InboxOutlined,
  PictureOutlined,
  ReloadOutlined,
  ScanOutlined,
  UploadOutlined,
} from '@ant-design/icons';
import { App, Button, Input, Modal, Segmented, Select } from 'antd';
import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { PageHead } from '../ui';
import {
  MATERIAL_IMAGES,
  RATIO,
  SOURCE_LABEL,
  SOURCE_TYPE,
  TYPES,
  checkAsset,
  materialWithStatus,
  needStatusClass,
  needStatusLabel,
  provenanceOf,
  scoreBest,
  statusClass,
} from './helpers';
import { TYPE_ICON } from './icons';

const DATA = window.YF_DATA;
const STORE = window.YF_STORE;
const API = window.YF_API;

export default function MockMaterialsPage() {
  const { message } = App.useApp();
  const [extra, setExtra] = useState<any[]>([]);
  const [tick, setTick] = useState(0);
  const [productId, setProductId] = useState<string>(() => {
    const first = DATA.materials[0]?.productId;
    return first || 'p1';
  });
  const [type, setType] = useState('ALL');
  const [status, setStatus] = useState('ALL');
  const [drawer, setDrawer] = useState<any>(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [upload, setUpload] = useState({ type: '主图', source: '供应商提供', name: '' });
  const [detecting, setDetecting] = useState(false);
  const [expandedNeed, setExpandedNeed] = useState<string | null>(null);
  const [view, setView] = useState<'assets' | 'match'>('assets');

  const products = useMemo(() => {
    const ids: string[] = [];
    DATA.materials.concat(extra).forEach((material: any) => {
      if (!ids.includes(material.productId)) ids.push(material.productId);
    });
    return ids.map((id) => STORE.getProduct(id)).filter(Boolean) as any[];
  }, [extra]);

  const product = products.find((item) => item.id === productId) || products[0];

  const materials = useMemo(() => {
    return DATA.materials
      .concat(extra)
      .filter((material: any) => material.productId === productId)
      .map((material: any, index: number) => ({
        ...materialWithStatus(material),
        image: material.image || MATERIAL_IMAGES[index % MATERIAL_IMAGES.length],
      }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [productId, extra, tick]);

  const [needs, setNeeds] = useState<any[]>(() => API.buildNeeds(productId));

  useEffect(() => {
    setNeeds(API.buildNeeds(productId));
    setExpandedNeed(null);
  }, [productId]);

  const pending = materials.filter((material: any) => material.effectiveStatus === '待审').length;
  const passed = materials.filter((material: any) => material.effectiveStatus === '合格').length;
  const needsPassed = needs.filter((need: any) => need.status === 'pass').length;
  const fallbackCount = needs.filter((need: any) => need.status === 'fallback').length;

  const filtered = materials.filter((material: any) => {
    if (type !== 'ALL' && material.type !== type) return false;
    if (status !== 'ALL' && material.effectiveStatus !== status) return false;
    return true;
  });

  const typeCounts: Record<string, number> = { ALL: materials.length };
  materials.forEach((material: any) => {
    typeCounts[material.type] = (typeCounts[material.type] || 0) + 1;
  });

  const refresh = () => {
    setTick((value) => value + 1);
    setNeeds(API.buildNeeds(productId));
  };

  const setAssetStatus = (materialId: string, next: string) => {
    STORE.setAssetStatus(materialId, next);
    setDrawer(null);
    refresh();
    message.success(next === '合格' ? '素材已确认合格，已同步到合格判定' : '素材已标记不合格，需重新补素材');
  };

  const batchDetect = () => {
    if (!pending) {
      message.warning('当前没有待审素材');
      return;
    }
    setDetecting(true);
    setTimeout(() => {
      let ok = 0;
      let hold = 0;
      materials
        .filter((material: any) => material.effectiveStatus === '待审')
        .forEach((material: any) => {
          if (Number(material.textRatio) <= 20 && Number(material.score) >= 80) {
            STORE.setAssetStatus(material.id, '合格');
            ok += 1;
          } else {
            hold += 1;
          }
        });
      setDetecting(false);
      refresh();
      message.success(`检测完成：${ok} 个合格${hold ? `，${hold} 个需人工修改` : ''}`);
    }, 650);
  };

  const approveAll = () => {
    let ok = 0;
    let blocked = 0;
    materials
      .filter((material: any) => material.effectiveStatus !== '合格')
      .forEach((material: any) => {
        if (Number(material.textRatio) <= 20) {
          STORE.setAssetStatus(material.id, '合格');
          ok += 1;
        } else {
          blocked += 1;
        }
      });
    refresh();
    message.success(`已确认 ${ok} 个素材合格${blocked ? `，${blocked} 个文字占比超标` : ''}`);
  };

  const approveNeed = (need: any) => {
    const passable = need.assets
      .filter((asset: any) => asset.effectiveStatus !== '合格' && Number(asset.textRatio) <= 20)
      .sort((a: any, b: any) => Number(b.score) - Number(a.score))[0];
    if (!passable) {
      message.warning('该 need 没有可确认的素材，请先补拍或重新生成');
      return;
    }
    STORE.setAssetStatus(passable.id, '合格');
    refresh();
    message.success(`已确认「${passable.title}」合格`);
  };

  const retryNeed = async (need: any) => {
    const updated = await API.regenerateNeed(productId, need.id);
    setNeeds((prev: any[]) => prev.map((item) => (item.id === need.id ? updated : item)));
    setTick((value) => value + 1);
    message.success(updated.status === 'fallback' ? '重试完成：仍低于 0.75，继续使用兜底图' : '已重跑该 need');
  };

  const rematch = () => {
    setNeeds(API.buildNeeds(productId));
    message.success('已按最新素材重新匹配');
  };

  const submitUpload = () => {
    const id = `mx${Date.now()}`;
    const spec = upload.type === '短视频' ? '1080×1920' : upload.type === 'A+图' ? '1464×600' : '1200×1200';
    const material = {
      id,
      productId,
      type: upload.type,
      title: upload.name.trim() || `本地上传 · ${upload.type}`,
      spec,
      ratio: RATIO[upload.type],
      textRatio: upload.type === '卖点图' ? 15 : 0,
      source: upload.source,
      status: '待审',
      score: 72,
      tone: 'paper',
      updated: '刚刚',
      provenance: {
        sourceType: SOURCE_TYPE[upload.source] || 'LOCAL_UPLOAD',
        sourceRef: `local://uploads/${id}.jpg`,
        license: upload.source === 'AI 生成' ? '内部生成，需人工核验' : '内部上传，待补充授权凭证',
        hash: `sha256:pending…${id.slice(-6)}`,
        capturedAt: '刚刚',
        verified: upload.source !== 'AI 生成',
      },
    };
    setExtra((prev) => prev.concat(material));
    setUploadOpen(false);
    setUpload({ type: '主图', source: '供应商提供', name: '' });
    refresh();
    message.success('素材已上传，进入待审队列');
  };

  const viewNeedAssets = (need: any) => {
    setType(need.type);
    setStatus('ALL');
    document.getElementById('asset-grid')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const steps = [
    { label: 'NEED ANALYSIS', metric: `${needs.length} 个`, desc: '来自 Listing + 图片计划' },
    {
      label: 'HYBRID RECALL',
      metric: 'Top 20',
      desc: `${needs.reduce((sum: number, need: any) => sum + (need.recallCount || 0), 0)} 条候选 · Dense + BM25`,
    },
    { label: 'RERANK', metric: 'Top 5', desc: 'Cross-encoder 精排' },
    {
      label: 'THRESHOLD',
      metric: '0.75',
      desc: `${needs.filter((need: any) => need.status !== 'pass' && scoreBest(need) < need.threshold).length} 个 need 低于阈值`,
    },
    { label: 'FALLBACK', metric: `${fallbackCount} 个`, desc: 'AI 生成 / 模板 / 人工' },
  ];

  return (
    <div className="materials-page">
      <PageHead
        eyebrow="ASSET & MATCHING"
        title="素材库与匹配"
        sub="统一管理商品素材，按 Listing 需求匹配并标记可用状态。"
        actions={
          <>
            <Link className="btn" to="/selection">
              返回选品池
            </Link>
            <Button icon={<ScanOutlined />} loading={detecting} onClick={batchDetect}>
              批量检测
            </Button>
            <Button type="primary" icon={<UploadOutlined />} onClick={() => setUploadOpen(true)}>
              上传素材
            </Button>
          </>
        }
      />

      <Segmented
        className="amz-view-switch"
        value={view}
        onChange={(value) => setView(value as 'assets' | 'match')}
        options={[
          { label: `素材库 (${materials.length})`, value: 'assets' },
          { label: `匹配 need (${needs.length})`, value: 'match' },
        ]}
      />

      <div style={{ display: view === 'assets' ? 'block' : 'none' }}>
      <section className="stat-grid">
        <article className="stat-card">
          <div className="stat-label">当前商品素材</div>
          <div className="stat-value">
            {materials.length}
            <small>个</small>
          </div>
          <div className="stat-meta">{product?.title || '—'}</div>
        </article>
        <article className="stat-card">
          <div className="stat-label">待审素材</div>
          <div className="stat-value">
            {pending}
            <small>个</small>
          </div>
          <div className="stat-meta">文字占比、尺寸、版权三类检测</div>
        </article>
        <article className="stat-card">
          <div className="stat-label">素材合格率</div>
          <div className="stat-value">
            {materials.length ? Math.round((passed / materials.length) * 100) : 0}
            <small>%</small>
          </div>
          <div className="stat-meta">合格 / 当前商品全部素材</div>
        </article>
        <article className="stat-card">
          <div className="stat-label">Need 完成度</div>
          <div className="stat-value">
            {needsPassed}/{needs.length}
            <small>组</small>
          </div>
          <div className="stat-meta">
            {needsPassed === needs.length
              ? '全部 need 已满足，可进入合格判定'
              : `${needs.length - needsPassed} 组待补${fallbackCount ? ` · ${fallbackCount} 组兜底` : ''}`}
          </div>
        </article>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <div className="panel-title">筛选素材</div>
            <div className="panel-sub">素材状态会实时同步到合格判定中心第二关</div>
          </div>
          <div className="panel-actions">
            <select className="select" value={productId} onChange={(event) => setProductId(event.target.value)}>
              {products.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.title}（{item.site}）
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className="panel-body">
          <div className="toolbar">
            <div className="toolbar-row between">
              <div className="chips">
                {['ALL', ...TYPES.filter((item) => typeCounts[item])].map((item) => (
                  <button
                    key={item}
                    type="button"
                    className={`chip ${type === item ? 'is-active' : ''}`}
                    onClick={() => setType(item)}
                  >
                    {item === 'ALL' ? '全部素材' : item}
                    <span className="count">{typeCounts[item] || 0}</span>
                  </button>
                ))}
              </div>
              <div className="toolbar-row">
                <select className="select" value={status} onChange={(event) => setStatus(event.target.value)}>
                  <option value="ALL">全部状态</option>
                  <option value="合格">合格</option>
                  <option value="待审">待审</option>
                  <option value="不合格">不合格</option>
                </select>
                <span className="hint">
                  显示 {filtered.length} / {materials.length} 个素材
                </span>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <div className="panel-title">素材匹配子图</div>
            <div className="panel-sub">need 分析 → Dense + BM25 召回 Top20 → Rerank Top5 → 阈值 0.75 → 兜底</div>
          </div>
          <span className={`tag ${fallbackCount ? 'amber' : 'jade'}`}>
            {fallbackCount ? `兜底 ${fallbackCount} 个` : '全部命中'}
          </span>
        </div>
        <div className="panel-body">
          <div className="subgraph-flow">
            {steps.map((step) => (
              <div className="sg-step" key={step.label}>
                <div className="sg-card">
                  <div className="sg-label">{step.label}</div>
                  <div className="sg-metric">{step.metric}</div>
                  <div className="sg-desc">{step.desc}</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <div className="panel-title">素材库</div>
            <div className="panel-sub">每张素材登记来源类型、授权、哈希与人工核验状态</div>
          </div>
          <div className="panel-actions">
            <span className="tag amber">待审 {pending}</span>
          </div>
        </div>
        <div className="panel-body">
          <div className="asset-grid" id="asset-grid">
            {filtered.length ? (
              filtered.map((material: any) => {
                const prov = provenanceOf(material);
                return (
                  <article className="asset-card" key={material.id} onClick={() => setDrawer(material)}>
                    <div
                      className={`asset-thumb tone-${material.tone}`}
                      style={
                        material.image
                          ? {
                              backgroundImage: `url(${material.image})`,
                              backgroundSize: 'cover',
                              backgroundPosition: 'center',
                            }
                          : undefined
                      }
                    >
                      <span className="type-tag">{material.type}</span>
                      <span className="spec-tag">
                        {material.spec} · {material.ratio}
                      </span>
                      {material.image ? null : TYPE_ICON[material.type] || <PictureOutlined />}
                    </div>
                    <div className="asset-body">
                      <div className="asset-title">{material.title}</div>
                      <div className="asset-meta">
                        <span className={`asset-status ${statusClass(material.effectiveStatus)}`}>
                          <span className="status-dot" />
                          {material.effectiveStatus}
                        </span>
                        <span className={`source-badge ${prov.verified ? 'verified' : 'unverified'}`}>
                          {SOURCE_LABEL[prov.sourceType] || prov.sourceType}
                          {prov.verified ? ' · 已核验' : ' · 待核验'}
                        </span>
                      </div>
                    </div>
                  </article>
                );
              })
            ) : (
              <div className="empty" style={{ gridColumn: '1 / -1' }}>
                <InboxOutlined />
                <strong>当前筛选下没有素材</strong>
                <span>切换类型或状态后重试</span>
              </div>
            )}
          </div>
        </div>
      </section>
      </div>

      <div style={{ display: view === 'match' ? 'block' : 'none' }}>
      <section className="panel">
        <div className="panel-head">
          <div>
            <div className="panel-title">Listing 素材匹配</div>
            <div className="panel-sub">
              {product?.title || ''} · Top20 召回 · Top5 精排 · 0.75 阈值 · 兜底
            </div>
          </div>
          <div className="panel-actions">
            <Button size="small" onClick={approveAll}>
              批量确认合格
            </Button>
            <Button size="small" type="primary" icon={<ReloadOutlined />} onClick={rematch}>
              重新匹配
            </Button>
          </div>
        </div>
        <div className="panel-body">
          <div className="need-list">
            {needs.length ? (
              needs.map((need: any) => {
                const best = scoreBest(need);
                return (
                  <div className="need-card" key={need.id}>
                    <div className="need-head">
                      <div>
                        <div className="need-title">{need.label}</div>
                        <div className="need-spec">
                          {need.spec} · 召回 {need.recallCount} → Top {need.candidates.length}
                        </div>
                      </div>
                      <div style={{ textAlign: 'right' }}>
                        <span className={`tag ${needStatusClass(need.status)}`}>{needStatusLabel(need.status)}</span>
                        <div className="hint" style={{ marginTop: 4 }}>
                          Top1 <span className="match-score">{best.toFixed(2)}</span> · 阈值 {need.threshold}
                        </div>
                      </div>
                    </div>
                    <div className="need-assets">
                      {need.assets.length ? (
                        need.assets.map((asset: any) => (
                          <span className="mini-asset" key={asset.id} onClick={() => setDrawer(asset)}>
                            <span className={`mini-thumb tone-${asset.tone}`}>
                              {TYPE_ICON[asset.type] || <PictureOutlined />}
                            </span>
                            <span>{asset.title}</span>
                            <span className={`asset-status ${statusClass(asset.effectiveStatus)}`}>
                              <span className="status-dot" />
                            </span>
                          </span>
                        ))
                      ) : (
                        <span className="hint">暂无匹配素材，需要补拍或生成</span>
                      )}
                    </div>

                    {expandedNeed === need.id && need.candidates.length ? (
                      <div className="candidate-list">
                        {need.candidates.map((candidate: any) => (
                          <div
                            className={`candidate-row ${candidate.score < need.threshold ? 'is-below' : ''}`}
                            key={candidate.materialId || candidate.title}
                          >
                            <span className="candidate-name">{candidate.title}</span>
                            <span className="candidate-score">{candidate.score.toFixed(2)}</span>
                            <span className="candidate-bar">
                              <span style={{ width: `${Math.round(candidate.score * 100)}%` }} />
                            </span>
                            <span className="kw-meta">
                              D {candidate.dense.toFixed(2)} · S {candidate.sparse.toFixed(2)}
                            </span>
                          </div>
                        ))}
                      </div>
                    ) : null}

                    {need.status === 'fallback' ? (
                      <div className="fallback-box">
                        <span style={{ color: 'var(--amber)', marginTop: 1 }}>
                          <CloseOutlined />
                        </span>
                        <div className="fb-main">
                          <strong>最佳候选低于 0.75，已走兜底</strong>
                          <p>{need.fallbackReason || '已生成兜底素材，需人工核验'}</p>
                          <div className="row-actions">
                            <button className="link-btn" type="button" onClick={() => retryNeed(need)}>
                              重新匹配
                            </button>
                            <button className="link-btn" type="button" onClick={() => message.info('已转人工拍摄（演示）')}>
                              转人工拍摄
                            </button>
                          </div>
                        </div>
                      </div>
                    ) : null}

                    <div className="row-actions" style={{ marginTop: 8, flexWrap: 'wrap', gap: 6 }}>
                      {need.candidates.length ? (
                        <button
                          className="link-btn"
                          type="button"
                          onClick={() => setExpandedNeed(expandedNeed === need.id ? null : need.id)}
                        >
                          候选 Top{need.candidates.length}
                        </button>
                      ) : null}
                      <button className="link-btn" type="button" onClick={() => retryNeed(need)}>
                        重做该 need
                      </button>
                      {need.status !== 'pass' ? (
                        <button className="link-btn" type="button" onClick={() => approveNeed(need)}>
                          确认该组合格
                        </button>
                      ) : null}
                      <button className="link-btn" type="button" onClick={() => viewNeedAssets(need)}>
                        查看素材
                      </button>
                    </div>
                  </div>
                );
              })
            ) : (
              <div className="empty">
                <InboxOutlined />
                <strong>还没有匹配任务</strong>
                <span>先上传素材或从选品池发起准入</span>
              </div>
            )}
          </div>
        </div>
      </section>
      </div>

      <footer className="page-foot">
        <span>素材与检测为原型的本地规则；正式版接图像审核、版权库与 AI 生成溯源</span>
        <span className="links">
          <Link to="/selection">← 选品采集池</Link>
          <Link to="/qualification">进入合格判定 →</Link>
        </span>
      </footer>

      {drawer ? (
        <>
          <div className="drawer-backdrop is-open" onClick={() => setDrawer(null)} />
          <aside className="drawer is-open" aria-label="素材详情">
            <div className="drawer-head">
              <div>
                <h2>{drawer.title}</h2>
                <div className="sub">
                  {drawer.type} · {drawer.spec} · 更新于 {drawer.updated}
                </div>
              </div>
              <button className="icon-btn" type="button" onClick={() => setDrawer(null)}>
                <CloseOutlined />
              </button>
            </div>
            <div className="drawer-body">
              <div className={`asset-preview tone-${drawer.tone}`}>
                {TYPE_ICON[drawer.type] || <PictureOutlined />}
              </div>
              <div className="drawer-section">
                <h3>素材信息</h3>
                <div className="kv-grid">
                  <div className="kv">
                    <small>类型</small>
                    <strong>{drawer.type}</strong>
                  </div>
                  <div className="kv">
                    <small>尺寸 / 比例</small>
                    <strong>
                      {drawer.spec} · {drawer.ratio}
                    </strong>
                  </div>
                  <div className="kv">
                    <small>文字占比</small>
                    <strong>{drawer.textRatio}%</strong>
                  </div>
                  <div className="kv">
                    <small>来源</small>
                    <strong>{drawer.source}</strong>
                  </div>
                  <div className="kv">
                    <small>检测分</small>
                    <strong>{drawer.score}</strong>
                  </div>
                  <div className="kv">
                    <small>当前状态</small>
                    <strong>
                      <span className={`tag ${needStatusClass(drawer.effectiveStatus === '合格' ? 'pass' : drawer.effectiveStatus === '不合格' ? 'fail' : 'pending')}`}>
                        {drawer.effectiveStatus}
                      </span>
                    </strong>
                  </div>
                </div>
              </div>
              <div className="drawer-section">
                <h3>来源与凭证</h3>
                {(() => {
                  const prov = provenanceOf(drawer);
                  return (
                    <>
                      <div className="provenance-row">
                        <span className="p-label">来源类型</span>
                        <span className="p-value">{SOURCE_LABEL[prov.sourceType] || prov.sourceType}</span>
                      </div>
                      <div className="provenance-row">
                        <span className="p-label">来源引用</span>
                        <span className="p-value">{prov.sourceRef}</span>
                      </div>
                      <div className="provenance-row">
                        <span className="p-label">授权 / 许可</span>
                        <span className="p-value">{prov.license}</span>
                      </div>
                      <div className="provenance-row">
                        <span className="p-label">内容哈希</span>
                        <span className="p-value">{prov.hash}</span>
                      </div>
                      <div className="provenance-row">
                        <span className="p-label">登记时间</span>
                        <span className="p-value">{prov.capturedAt}</span>
                      </div>
                      <div className="provenance-row">
                        <span className="p-label">人工核验</span>
                        <span className="p-value">
                          <span className={`tag ${prov.verified ? 'jade' : 'amber'}`}>
                            {prov.verified ? '已核验' : '待核验'}
                          </span>
                        </span>
                      </div>
                      {!prov.verified ? (
                        <p className="hint" style={{ marginTop: 8 }}>
                          未核验素材（尤其是 AI 生成）不能进入最终内容包，需人工确认来源与授权。
                        </p>
                      ) : null}
                    </>
                  );
                })()}
              </div>
              <div className="drawer-section">
                <h3>检测项</h3>
                {checkAsset(drawer).map(([label, ok, actual]) => (
                  <div className="rule-row" key={label}>
                    <span className="left">
                      <span className={`check-icon ${ok ? 'pass' : 'fail'}`}>
                        {ok ? <CheckOutlined /> : <CloseOutlined />}
                      </span>
                      {label}
                    </span>
                    <span className="mono" style={{ fontSize: 11 }}>
                      {actual}
                    </span>
                  </div>
                ))}
              </div>
            </div>
            <div className="drawer-foot">
              <button className="btn btn-danger" type="button" onClick={() => setAssetStatus(drawer.id, '不合格')}>
                标记不合格
              </button>
              <button className="btn btn-primary" type="button" onClick={() => setAssetStatus(drawer.id, '合格')}>
                确认合格
              </button>
            </div>
          </aside>
        </>
      ) : null}

      <Modal
        title="上传素材"
        open={uploadOpen}
        onCancel={() => setUploadOpen(false)}
        onOk={submitUpload}
        okText="提交待审"
        cancelText="取消"
      >
        <div style={{ display: 'grid', gap: 12 }}>
          <div>
            <div className="hint" style={{ marginBottom: 5 }}>
              素材类型
            </div>
            <Select
              style={{ width: '100%' }}
              value={upload.type}
              onChange={(value) => setUpload({ ...upload, type: value })}
              options={TYPES.map((item) => ({ value: item, label: item }))}
            />
          </div>
          <div>
            <div className="hint" style={{ marginBottom: 5 }}>
              来源
            </div>
            <Select
              style={{ width: '100%' }}
              value={upload.source}
              onChange={(value) => setUpload({ ...upload, source: value })}
              options={['供应商提供', 'AI 生成', '知虾采集', '本地上传'].map((item) => ({ value: item, label: item }))}
            />
          </div>
          <div>
            <div className="hint" style={{ marginBottom: 5 }}>
              素材名称
            </div>
            <Input
              value={upload.name}
              placeholder="例如 收纳箱客厅场景图"
              onChange={(event) => setUpload({ ...upload, name: event.target.value })}
            />
          </div>
          <div>
            <div className="hint" style={{ marginBottom: 5 }}>
              选择文件
            </div>
            <input className="input" type="file" accept="image/*,video/*" style={{ width: '100%' }} />
            <div className="hint" style={{ marginTop: 5 }}>
              当前为原型：登记素材元数据与来源凭证，不做真实上传/转码。
            </div>
          </div>
        </div>
      </Modal>
    </div>
  );
}
