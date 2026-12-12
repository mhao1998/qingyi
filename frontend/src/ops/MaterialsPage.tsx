import {
  ArrowRightOutlined,
  CheckOutlined,
  CloseOutlined,
  InboxOutlined,
  LayoutOutlined,
  PictureOutlined,
  ReloadOutlined,
  ScanOutlined,
  TagsOutlined,
  UploadOutlined,
  VideoCameraOutlined,
  ZoomInOutlined,
} from '@ant-design/icons';
import { Button, Input, Modal, Segmented, Select, Space, Spin, Table, Tag, message } from 'antd';
import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { useProduct } from '../product-context';
import { PageHead, siteName } from './ui';
import './ops.css';

const DATA = window.YF_DATA;
const STORE = window.YF_STORE;
const API = window.YF_API;

const TYPES = ['主图', '场景图', '细节图', '卖点图', 'A+图', '短视频'];
const MATERIAL_IMAGES = [
  '/api/candidates/pz_643007271/image',
  '/api/candidates/pz_655894931/image',
  '/api/candidates/pz_757197811/image',
];
const RATIO: Record<string, string> = {
  主图: '1:1',
  场景图: '3:4',
  细节图: '1:1',
  卖点图: '1:1',
  'A+图': '2.44:1',
  短视频: '9:16',
};

const TYPE_ICON: Record<string, ReactNode> = {
  主图: <PictureOutlined />,
  场景图: <PictureOutlined />,
  细节图: <ZoomInOutlined />,
  卖点图: <TagsOutlined />,
  'A+图': <LayoutOutlined />,
  短视频: <VideoCameraOutlined />,
};

const SOURCE_TYPE: Record<string, string> = {
  知虾采集: 'SHOPEE_LISTING',
  供应商提供: 'SUPPLIER_DELIVERY',
  'AI 生成': 'AI_GENERATED',
  本地上传: 'LOCAL_UPLOAD',
};

const SOURCE_LABEL: Record<string, string> = {
  SHOPEE_LISTING: '知虾商品图',
  SUPPLIER_DELIVERY: '供应商实拍',
  AI_GENERATED: 'AI 生成',
  LOCAL_UPLOAD: '本地上传',
};

function statusClass(status: string) {
  if (status === '合格') return 'pass';
  if (status === '不合格') return 'fail';
  return 'pending';
}

function needStatusLabel(status: string) {
  if (status === 'pass') return '合格';
  if (status === 'fallback') return '兜底待审';
  if (status === 'fail') return '不合格';
  return '待确认';
}

function needStatusClass(status: string) {
  if (status === 'pass') return 'jade';
  if (status === 'fallback') return 'orange';
  if (status === 'fail') return 'red';
  return 'amber';
}

function materialWithStatus(material: any) {
  return { ...material, effectiveStatus: STORE.effectiveStatus(material) };
}

function provenanceOf(material: any) {
  return material.provenance || {
    sourceType: 'LOCAL_UPLOAD',
    sourceRef: `local://materials/${material.id}`,
    license: '待补充授权',
    hash: '—',
    capturedAt: material.updated,
    verified: false,
  };
}

function checkAsset(material: any) {
  const expected = RATIO[material.type];
  const dims = String(material.spec || '').split('×').map(Number);
  const sizePass =
    material.type === 'A+图'
      ? (dims[0] || 0) >= 1464
      : material.type === '短视频'
        ? (dims[1] || 0) >= 1920
        : (dims[0] || 0) >= 1000 && (dims[1] || 0) >= 1000;
  return [
    ['尺寸符合平台规范', sizePass, material.spec],
    [`比例符合 ${expected}`, material.ratio === expected, material.ratio],
    ['文字占比 ≤ 20%', Number(material.textRatio) <= 20, `${material.textRatio}%`],
    ['来源可追溯', true, material.source],
  ] as [string, boolean, string][];
}

function scoreBest(need: any) {
  return need.candidates?.length
    ? Math.max(...need.candidates.map((candidate: any) => candidate.score))
    : 0;
}

function MockMaterialsPage() {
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

/* ---------- 任务模式：真实 need + 匹配结果 ---------- */

const ASSET_TYPE_LABEL: Record<string, string> = {
  IMAGE_WHITE_BG: '白底主图',
  IMAGE_SCENE: '场景图',
  IMAGE_SPEC: '规格图',
  IMAGE_DETAIL: '细节图',
  VIDEO_CLIP: '演示视频',
  VIDEO_SCENE: '场景视频',
  GENERATED_IMAGE: '兜底生成图',
};

const ASSET_TYPE_ICON: Record<string, ReactNode> = {
  IMAGE_WHITE_BG: <PictureOutlined />,
  IMAGE_SCENE: <PictureOutlined />,
  IMAGE_SPEC: <LayoutOutlined />,
  IMAGE_DETAIL: <ZoomInOutlined />,
  VIDEO_CLIP: <VideoCameraOutlined />,
  VIDEO_SCENE: <VideoCameraOutlined />,
  GENERATED_IMAGE: <PictureOutlined />,
};

function assetTypeLabel(type?: string) {
  return ASSET_TYPE_LABEL[type || ''] || type || '素材';
}

function isVideoAsset(asset: any) {
  return String(asset?.object_key || '').endsWith('.json');
}

export default function MaterialsPage({ mode: forcedMode }: { mode?: 'task' } = {}) {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { product } = useProduct();
  const urlTaskId = params.get('task') || '';
  const taskId = urlTaskId || product?.taskId || '';
  const mode: 'task' | 'library' = urlTaskId || forcedMode === 'task' ? 'task' : 'library';

  return (
    <>
      <div className="materials-mode-switch">
        <span className="materials-mode-label">视图</span>
        <Segmented
          value={mode}
          onChange={(value) => {
            if (value === 'task') {
              navigate(taskId ? `/materials/task?task=${taskId}` : '/materials/task');
            } else {
              navigate('/materials');
            }
          }}
          options={[
            { label: '任务素材', value: 'task' },
            { label: '素材库总览', value: 'library' },
          ]}
        />
        {mode === 'task' && taskId ? (
          <span className="hint">
            当前商品任务 {taskId} · 按 need 逐条确认，G3 需要全部确认合格
          </span>
        ) : null}
        {mode === 'library' && !product?.taskId ? (
          <span className="hint">在顶部选定商品后，可切到该任务素材</span>
        ) : null}
      </div>
      {mode === 'task' ? (
        taskId ? (
          <TaskMaterialsPage taskId={taskId} />
        ) : (
          <TaskPicker />
        )
      ) : (
        <LibraryPage />
      )}
    </>
  );
}

function TaskPicker() {
  const navigate = useNavigate();
  const [tasks, setTasks] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .listTasks()
      .then((rows) => setTasks(rows))
      .catch(() => message.error('任务列表加载失败'))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="materials-page">
      <PageHead
        eyebrow="TASK MATERIALS"
        title="任务素材"
        sub="选择一个任务，查看它的素材 need、匹配结果与人工确认"
        actions={
          <Link className="btn" to="/tasks">
            商品任务
          </Link>
        }
      />
      <section className="panel">
        <div className="panel-head">
          <div>
            <div className="panel-title">选择任务（{tasks.length}）</div>
            <div className="panel-sub">也可以先在顶部选定商品，再回到本页会自动带入</div>
          </div>
        </div>
        <div className="panel-body">
          <Table
            rowKey="id"
            loading={loading}
            dataSource={tasks}
            pagination={{ pageSize: 8, showSizeChanger: false }}
            onRow={(record: any) => ({
              onClick: () => navigate(`/materials/task?task=${record.id}`),
              style: { cursor: 'pointer' },
            })}
            columns={[
              {
                title: '任务',
                dataIndex: 'product_name',
                render: (value: string, record: any) => (
                  <div>
                    <strong>{value || record.id}</strong>
                    <div className="ops-mono">{record.id}</div>
                  </div>
                ),
              },
              {
                title: '平台/站点',
                width: 130,
                render: (_: any, record: any) => `${record.platform} / ${record.site}`,
              },
              {
                title: '状态',
                dataIndex: 'status',
                width: 120,
                render: (value: string) => (
                  <Tag color={value === 'COMPLETED' ? 'green' : value === 'FAILED' ? 'red' : 'gold'}>
                    {value}
                  </Tag>
                ),
              },
              {
                title: '当前节点',
                dataIndex: 'current_node',
                width: 160,
                render: (value: string) => <span className="ops-mono">{value || '—'}</span>,
              },
              {
                title: '版本',
                dataIndex: 'content_revision',
                width: 80,
                render: (value: number) => `r${value}`,
              },
              {
                title: '操作',
                width: 100,
                render: (_: any, record: any) => (
                  <Link to={`/materials/task?task=${record.id}`}>打开素材</Link>
                ),
              },
            ]}
          />
        </div>
      </section>
    </div>
  );
}

function TaskMaterialsPage({ taskId }: { taskId: string }) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [view, setView] = useState<'match' | 'assets'>('match');
  const [busyNeed, setBusyNeed] = useState('');
  const [deciding, setDeciding] = useState('');
  const [rejectTarget, setRejectTarget] = useState<any>(null);
  const [rejectNote, setRejectNote] = useState('');
  const [assetTask, setAssetTask] = useState<any>(null);

  const load = async () => {
    setLoading(true);
    try {
      setData(await api.getTaskMaterials(taskId));
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '加载任务素材失败');
      setData(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [taskId]);

  const needs: any[] = data?.needs || [];
  const matches: any[] = data?.matches || [];
  const library: any[] = data?.library || [];
  const task = data?.task || {};

  const matchByNeed = useMemo(() => {
    const map: Record<string, any> = {};
    matches.forEach((item: any) => {
      map[item.need_id] = item;
    });
    return map;
  }, [matches]);

  const matched = matches.filter((item: any) => item.status === 'MATCHED').length;
  const fallback = matches.filter((item: any) => item.status === 'FALLBACK').length;
  const reviewSummary = data?.review_summary || {
    total: needs.length,
    approved: 0,
    rejected: 0,
    pending: needs.length,
  };

  const approve = async (needId: string) => {
    setDeciding(needId);
    try {
      await api.decideMaterial(taskId, needId, { status: 'approved', reviewer: 'operator' });
      message.success('已确认合格，写回任务素材状态');
      await load();
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '确认失败');
    } finally {
      setDeciding('');
    }
  };

  const submitReject = async () => {
    if (!rejectTarget) return;
    if (!rejectNote.trim()) {
      message.warning('请填写驳回原因');
      return;
    }
    setDeciding(rejectTarget.need_id);
    try {
      await api.decideMaterial(taskId, rejectTarget.need_id, {
        status: 'rejected',
        note: rejectNote.trim(),
        reviewer: 'operator',
      });
      message.success('已标记不合格，任务素材状态已更新');
      setRejectTarget(null);
      setRejectNote('');
      await load();
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '驳回失败');
    } finally {
      setDeciding('');
    }
  };

  const revoke = async (needId: string) => {
    try {
      await api.revokeMaterialDecision(taskId, needId);
      message.success('已撤销该 need 的确认');
      await load();
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '撤销失败');
    }
  };

  const openAssetTask = (asset: any) => {
    setAssetTask(asset);
  };

  const retry = async (needId: string) => {
    setBusyNeed(needId);
    try {
      await api.regenerateMaterial(taskId, needId);
      message.success('已重跑该 need，匹配结果已刷新');
      await load();
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '重跑失败');
    } finally {
      setBusyNeed('');
    }
  };

  const thumb = (asset: any, size = 30) => {
    if (asset?.url && !isVideoAsset(asset)) {
      return (
        <span
          className="task-mat-thumb"
          style={{ width: size, height: size, backgroundImage: `url(${asset.url})` }}
        />
      );
    }
    return (
      <span className="task-mat-thumb" style={{ width: size, height: size }}>
        {ASSET_TYPE_ICON[asset?.asset_type] || <PictureOutlined />}
      </span>
    );
  };

  return (
    <div className="materials-page">
      <PageHead
        eyebrow="TASK MATERIALS"
        title="任务素材与匹配"
        sub={`${task.product_name || taskId} · ${siteName(task.site || '')} · r${data?.content_revision ?? 1} · 直接读取任务 need 与检索匹配结果`}
        actions={
          <>
            <Link className="btn" to={`/tasks/${taskId}`}>
              返回任务详情
            </Link>
            <Button icon={<ReloadOutlined />} loading={loading} onClick={load}>
              刷新
            </Button>
          </>
        }
      />

      <div className="task-mat-banner">
        <span className="tag blue">任务 {taskId}</span>
        <span className="tag orange">素材任务 {data?.material_task_id || '—'}</span>
        <span className="tag">内容版本 r{data?.content_revision ?? 1}</span>
        <span className="tag jade">已确认 {reviewSummary.approved}/{reviewSummary.total}</span>
        <span className="tag">库内素材 {library.length}</span>
        {data?.product_id ? <span className="tag">product {data.product_id}</span> : null}
        <span className="hint" style={{ marginLeft: 'auto' }}>
          G3 需要全部 need 确认合格后才能通过
        </span>
      </div>

      {loading && !data ? (
        <div className="empty" style={{ padding: '60px 0' }}>
          <Spin />
          <span>正在读取任务素材…</span>
        </div>
      ) : (
        <>
          <section className="stat-grid">
            <article className="stat-card">
              <div className="stat-label">Need 数</div>
              <div className="stat-value">
                {needs.length}
                <small>组</small>
              </div>
              <div className="stat-meta">来自 Listing 卖点与图片计划</div>
            </article>
            <article className="stat-card">
              <div className="stat-label">命中素材</div>
              <div className="stat-value">
                {matched}
                <small>组</small>
              </div>
              <div className="stat-meta">rerank ≥ 0.75，可直接进 G3</div>
            </article>
            <article className="stat-card">
              <div className="stat-label">兜底待审</div>
              <div className="stat-value">
                {fallback}
                <small>组</small>
              </div>
              <div className="stat-meta">{fallback ? '需人工核验生成图' : '没有兜底素材'}</div>
            </article>
            <article className="stat-card">
              <div className="stat-label">人工确认</div>
              <div className="stat-value">
                {reviewSummary.approved}
                <small>/ {reviewSummary.total}</small>
              </div>
              <div className="stat-meta">
                {reviewSummary.rejected
                  ? `驳回 ${reviewSummary.rejected} · 待确认 ${reviewSummary.pending}`
                  : reviewSummary.pending
                    ? `待确认 ${reviewSummary.pending} 组`
                    : '全部 need 已确认'}
              </div>
            </article>
          </section>

          <Segmented
            className="amz-view-switch"
            value={view}
            onChange={(value) => setView(value as 'match' | 'assets')}
            options={[
              { label: `匹配 need (${needs.length})`, value: 'match' },
              { label: `素材库 (${library.length})`, value: 'assets' },
            ]}
          />

          {view === 'match' ? (
            <section className="panel">
              <div className="panel-head">
                <div>
                  <div className="panel-title">Listing 素材 need（{needs.length}）</div>
                  <div className="panel-sub">每个 need 对应一个卖点或场景，候选为 Top5 精排结果</div>
                </div>
                <div className="panel-actions">
                  <span className={`tag ${fallback ? 'amber' : 'jade'}`}>
                    {fallback ? `兜底 ${fallback} 组` : '全部命中'}
                  </span>
                </div>
              </div>
              <div className="panel-body">
                <div className="need-list">
                  {needs.length ? (
                    needs.map((need: any) => {
                      const match = matchByNeed[need.need_id];
                      const asset = match?.asset;
                      const score = Number(match?.rerank_score || 0);
                      const candidates: any[] = match?.candidates || [];
                      const isFallback = match?.status === 'FALLBACK';
                      return (
                        <div className="need-card" key={need.need_id}>
                          <div className="need-head">
                            <div>
                              <div className="need-title">{need.excerpt || need.need_id}</div>
                              <div className="need-spec">{need.query || '未记录检索 query'}</div>
                            </div>
                            <div style={{ textAlign: 'right' }}>
                              <span className={`tag ${isFallback ? 'amber' : match ? 'jade' : 'red'}`}>
                                {isFallback ? '兜底待审' : match ? '命中' : '缺素材'}
                              </span>
                              <div className="hint" style={{ marginTop: 4 }}>
                                Top1 <span className="match-score">{score.toFixed(2)}</span> · 阈值 0.75
                              </div>
                              {match?.review ? (
                                <div style={{ marginTop: 4 }}>
                                  <span className={`tag ${match.review.status === 'APPROVED' ? 'jade' : 'red'}`}>
                                    {match.review.status === 'APPROVED' ? '已确认合格' : '已驳回'}
                                  </span>
                                </div>
                              ) : null}
                            </div>
                          </div>
                          <div className="need-assets">
                            {asset ? (
                              <span className="mini-asset">
                                {thumb(asset)}
                                <span>
                                  {assetTypeLabel(asset.asset_type)} · {asset.id}
                                  {asset.asset_type === 'GENERATED_IMAGE' ? ' · 示意占位' : ''}
                                </span>
                              </span>
                            ) : (
                              <span className="hint">暂无匹配素材，可重跑该 need 或补拍</span>
                            )}
                          </div>
                          {candidates.length ? (
                            <div className="candidate-list">
                              {candidates.map((candidate: any) => {
                                const value = Number(candidate.score || 0);
                                return (
                                  <div
                                    className={`candidate-row ${value < 0.75 ? 'is-below' : ''}`}
                                    key={`${need.need_id}-${candidate.material_id}`}
                                  >
                                    <span className="candidate-name">{candidate.material_id}</span>
                                    <span className="candidate-score">{value.toFixed(2)}</span>
                                    <span className="candidate-bar">
                                      <span style={{ width: `${Math.round(value * 100)}%` }} />
                                    </span>
                                    <span className="kw-meta">{assetTypeLabel(candidate.asset_type)}</span>
                                  </div>
                                );
                              })}
                            </div>
                          ) : null}
                          <div className="row-actions" style={{ marginTop: 8, gap: 6 }}>
                            {match?.review?.status === 'APPROVED' ? (
                              <button className="link-btn" type="button" onClick={() => revoke(need.need_id)}>
                                撤销确认
                              </button>
                            ) : (
                              <>
                                <button
                                  className="link-btn"
                                  type="button"
                                  disabled={!asset || deciding === need.need_id}
                                  onClick={() => approve(need.need_id)}
                                >
                                  {deciding === need.need_id ? '提交中…' : '确认合格'}
                                </button>
                                <button
                                  className="link-btn danger"
                                  type="button"
                                  onClick={() => {
                                    setRejectTarget(need);
                                    setRejectNote('');
                                  }}
                                >
                                  标记不合格
                                </button>
                                {match?.review ? (
                                  <button className="link-btn" type="button" onClick={() => revoke(need.need_id)}>
                                    撤销驳回
                                  </button>
                                ) : null}
                              </>
                            )}
                            <button
                              className="link-btn"
                              type="button"
                              disabled={busyNeed === need.need_id}
                              onClick={() => retry(need.need_id)}
                            >
                              {busyNeed === need.need_id ? '重跑中…' : '重做该 need'}
                            </button>
                            {asset?.url ? (
                              <button
                                className="link-btn"
                                type="button"
                                onClick={() => window.open(asset.url, '_blank', 'noopener')}
                              >
                                打开素材文件
                              </button>
                            ) : null}
                          </div>
                          {match?.review?.note ? (
                            <div className="hint" style={{ marginTop: 6 }}>
                              确认备注：{match.review.note} · {match.review.reviewer} · {match.review.updated_at}
                            </div>
                          ) : null}
                        </div>
                      );
                    })
                  ) : (
                    <div className="empty">
                      <InboxOutlined />
                      <strong>这个任务还没有素材 need</strong>
                      <span>任务跑到「素材匹配」节点后会出现</span>
                    </div>
                  )}
                </div>
              </div>
            </section>
          ) : (
            <section className="panel">
              <div className="panel-head">
                <div>
                  <div className="panel-title">库内素材（{library.length}）</div>
                  <div className="panel-sub">
                    来自 material_asset；图片由 /api/materials/:id/file 提供；兜底图为示意占位，替换实拍后继承同一 need
                  </div>
                </div>
                <div className="panel-actions">
                  <span className="tag">{data?.product_id || '全部商品'}</span>
                </div>
              </div>
              <div className="panel-body">
                <div className="asset-grid">
                  {library.length ? (
                    library.map((asset: any) => {
                      const showImage = asset.url && !isVideoAsset(asset);
                      return (
                        <article className="asset-card" key={asset.id}>
                          <div
                            className="asset-thumb tone-paper"
                            style={
                              showImage
                                ? {
                                    backgroundImage: `url(${asset.url})`,
                                    backgroundSize: 'cover',
                                    backgroundPosition: 'center',
                                  }
                                : undefined
                            }
                          >
                            <span className="type-tag">{assetTypeLabel(asset.asset_type)}</span>
                            <span className="spec-tag">
                              {asset.width}×{asset.height}
                            </span>
                            {showImage ? null : ASSET_TYPE_ICON[asset.asset_type] || <PictureOutlined />}
                          </div>
                          <div className="asset-body">
                            <div className="asset-title">{asset.id}</div>
                            <div className="asset-meta">
                              <span className={`source-badge ${asset.index_status === 'INDEXED' ? 'verified' : 'unverified'}`}>
                                {asset.index_status === 'INDEXED' ? '已索引' : asset.index_status || '待索引'}
                              </span>
                              <span className="hint">{asset.product_id || '—'}</span>
                            </div>
                            <div className="need-spec" style={{ marginTop: 6 }}>
                              {(asset.tags || []).slice(0, 4).join(' · ') || '无标签'}
                            </div>
                            <div style={{ marginTop: 8 }}>
                              <Button size="small" onClick={() => openAssetTask(asset)}>
                                以此素材建任务
                              </Button>
                            </div>
                          </div>
                        </article>
                      );
                    })
                  ) : (
                    <div className="empty" style={{ gridColumn: '1 / -1' }}>
                      <InboxOutlined />
                      <strong>素材库里还没有资产</strong>
                      <span>先跑一次任务素材匹配</span>
                    </div>
                  )}
                </div>
              </div>
            </section>
          )}
        </>
      )}

      <Modal
        title="标记不合格"
        open={!!rejectTarget}
        onCancel={() => setRejectTarget(null)}
        onOk={submitReject}
        okText="提交驳回"
        cancelText="取消"
        confirmLoading={!!deciding}
        okButtonProps={{ danger: true }}
      >
        <div style={{ marginBottom: 8, fontSize: 12, color: '#5c6862' }}>
          {rejectTarget?.excerpt || rejectTarget?.need_id}
        </div>
        <Input.TextArea
          rows={3}
          value={rejectNote}
          placeholder="例如：背景杂乱需要重拍 / 授权凭证缺失"
          onChange={(event) => setRejectNote(event.target.value)}
        />
      </Modal>

      <AssetTaskModal
        asset={assetTask}
        defaults={{ name: task.product_name, site: task.site, category: task.category }}
        onClose={() => setAssetTask(null)}
      />

      <footer className="page-foot">
        <span>任务素材为真实数据：need 来自 material_need，匹配来自任务 State / material_match</span>
        <span className="links">
          <Link to={`/tasks/${taskId}`}>← 返回任务</Link>
          <Link to={`/qualification${task.candidate_id ? `?product=${task.candidate_id}` : ''}`}>进入合格判定 →</Link>
        </span>
      </footer>
    </div>
  );
}

function AssetTaskModal({
  asset,
  defaults,
  onClose,
}: {
  asset: any;
  defaults: { name?: string; site?: string; category?: string };
  onClose: () => void;
}) {
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: '', site: 'US', category: 'home' });
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    if (!asset) return;
    setForm({
      name: defaults.name || asset.id,
      site: defaults.site || 'US',
      category: defaults.category || 'home',
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [asset?.id]);

  const submit = async () => {
    if (!asset) return;
    if (!form.name.trim()) {
      message.warning('请填写商品名');
      return;
    }
    setCreating(true);
    try {
      const created = await api.createTask({
        product_name: form.name.trim(),
        site: form.site,
        category: form.category,
        mode: 'NEW_PRODUCT',
        material_asset_id: asset.id,
      });
      await api.runTask(created.id);
      message.success('已从素材发起任务，正在运行');
      onClose();
      navigate(`/tasks/${created.id}`);
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '发起任务失败');
    } finally {
      setCreating(false);
    }
  };

  return (
    <Modal
      title="用该素材发起任务"
      open={!!asset}
      onCancel={onClose}
      onOk={submit}
      okText="创建并运行"
      cancelText="取消"
      confirmLoading={creating}
    >
      <div className="hint" style={{ marginBottom: 10 }}>
        素材 {asset?.id} · {asset?.product_id}
      </div>
      <div style={{ display: 'grid', gap: 10 }}>
        <Input
          value={form.name}
          placeholder="商品名"
          onChange={(event) => setForm((prev) => ({ ...prev, name: event.target.value }))}
        />
        <div style={{ display: 'flex', gap: 10 }}>
          <Select
            value={form.site}
            style={{ width: 130 }}
            onChange={(value) => setForm((prev) => ({ ...prev, site: value }))}
            options={[
              { value: 'US', label: '美国 US' },
              { value: 'UK', label: '英国 UK' },
              { value: 'DE', label: '德国 DE' },
              { value: 'JP', label: '日本 JP' },
            ]}
          />
          <Select
            value={form.category}
            style={{ width: 150 }}
            onChange={(value) => setForm((prev) => ({ ...prev, category: value }))}
            options={[
              { value: 'home', label: '家居 home' },
              { value: 'apparel', label: '服饰 apparel' },
              { value: 'accessories', label: '配饰 accessories' },
            ]}
          />
        </div>
      </div>
      <div className="hint" style={{ marginTop: 10 }}>
        创建后会立即运行 AI 链路，并把素材来源记为 MATERIAL_LIBRARY。
      </div>
    </Modal>
  );
}

function LibraryPage() {
  const [assets, setAssets] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const [type, setType] = useState('ALL');
  const [product, setProduct] = useState('ALL');
  const [keyword, setKeyword] = useState('');
  const [assetTask, setAssetTask] = useState<any>(null);

  const load = async () => {
    setLoading(true);
    try {
      const data = await api.listMaterials();
      setAssets(data.assets || []);
      setFailed(false);
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const products = useMemo(
    () => Array.from(new Set(assets.map((item) => item.product_id).filter(Boolean))) as string[],
    [assets],
  );

  const filtered = useMemo(
    () =>
      assets.filter((asset) => {
        const kind = String(asset.asset_type || '');
        if (type === 'IMAGE' && !kind.startsWith('IMAGE')) return false;
        if (type === 'VIDEO' && !kind.startsWith('VIDEO')) return false;
        if (type === 'GENERATED' && kind !== 'GENERATED_IMAGE') return false;
        if (product !== 'ALL' && asset.product_id !== product) return false;
        if (!keyword) return true;
        return `${asset.id} ${(asset.tags || []).join(' ')} ${asset.product_id || ''}`
          .toLowerCase()
          .includes(keyword.toLowerCase());
      }),
    [assets, type, product, keyword],
  );

  if (failed) {
    return <MockMaterialsPage />;
  }

  const imageCount = assets.filter((asset) => String(asset.asset_type).startsWith('IMAGE')).length;
  const videoCount = assets.filter((asset) => String(asset.asset_type).startsWith('VIDEO')).length;
  const indexedCount = assets.filter((asset) => asset.index_status === 'INDEXED').length;

  return (
    <div className="materials-page">
      <PageHead
        eyebrow="ASSET LIBRARY"
        title="素材库"
        sub={`来自 material_asset 的 ${assets.length} 个资产；图片/视频文件由后端 /api/materials/:id/file 提供`}
        actions={
          <>
            <Link className="btn" to="/tasks">
              查看任务 need →
            </Link>
            <Button icon={<ReloadOutlined />} loading={loading} onClick={load}>
              刷新
            </Button>
          </>
        }
      />

      <section className="stat-grid">
        <article className="stat-card">
          <div className="stat-label">素材资产</div>
          <div className="stat-value">
            {assets.length}
            <small>个</small>
          </div>
          <div className="stat-meta">{products.length} 个商品</div>
        </article>
        <article className="stat-card">
          <div className="stat-label">图片 / 视频</div>
          <div className="stat-value">
            {imageCount}
            <small>/ {videoCount}</small>
          </div>
          <div className="stat-meta">图片含白底、场景、规格、细节</div>
        </article>
        <article className="stat-card">
          <div className="stat-label">已索引</div>
          <div className="stat-value">
            {indexedCount}
            <small>个</small>
          </div>
          <div className="stat-meta">INDEXED 可直接参与匹配</div>
        </article>
        <article className="stat-card">
          <div className="stat-label">待索引</div>
          <div className="stat-value">
            {assets.length - indexedCount}
            <small>个</small>
          </div>
          <div className="stat-meta">生成图需人工确认</div>
        </article>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <div className="panel-title">素材资产（{filtered.length}）</div>
            <div className="panel-sub">真实资产来自 material_asset；任务内的 need 匹配在「任务素材」模式查看</div>
          </div>
          <div className="panel-actions">
            <Segmented
              value={type}
              onChange={(value) => setType(String(value))}
              options={[
                { label: '全部', value: 'ALL' },
                { label: '图片', value: 'IMAGE' },
                { label: '视频', value: 'VIDEO' },
                { label: 'AI 生成', value: 'GENERATED' },
              ]}
            />
          </div>
        </div>
        <div className="panel-body">
          <Space wrap style={{ marginBottom: 12 }}>
            <Select
              value={product}
              style={{ width: 220 }}
              onChange={(value) => setProduct(value)}
              options={[
                { value: 'ALL', label: '全部商品' },
                ...products.map((item) => ({ value: item, label: item })),
              ]}
            />
            <Input.Search
              allowClear
              placeholder="搜索素材 ID / 标签 / 商品"
              style={{ width: 260 }}
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
            <span className="hint">
              显示 {filtered.length} / {assets.length}
            </span>
          </Space>

          {loading ? (
            <div className="empty" style={{ padding: '40px 0' }}>
              <Spin />
              <span>正在读取素材库…</span>
            </div>
          ) : (
            <div className="asset-grid">
              {filtered.length ? (
                filtered.map((asset) => {
                  const showImage = asset.url && !isVideoAsset(asset);
                  return (
                    <article className="asset-card" key={asset.id}>
                      <div
                        className="asset-thumb tone-paper"
                        style={
                          showImage
                            ? {
                                backgroundImage: `url(${asset.url})`,
                                backgroundSize: 'cover',
                                backgroundPosition: 'center',
                              }
                            : undefined
                        }
                      >
                        <span className="type-tag">{assetTypeLabel(asset.asset_type)}</span>
                        <span className="spec-tag">
                          {asset.width}×{asset.height}
                        </span>
                        {showImage ? null : ASSET_TYPE_ICON[asset.asset_type] || <PictureOutlined />}
                      </div>
                      <div className="asset-body">
                        <div className="asset-title">{asset.id}</div>
                        <div className="asset-meta">
                          <span
                            className={`source-badge ${
                              asset.index_status === 'INDEXED' ? 'verified' : 'unverified'
                            }`}
                          >
                            {asset.index_status === 'INDEXED' ? '已索引' : asset.index_status || '待索引'}
                          </span>
                          <span className="hint">{asset.product_id || '—'}</span>
                        </div>
                        <div className="need-spec" style={{ marginTop: 6 }}>
                          {(asset.tags || []).slice(0, 4).join(' · ') || '无标签'}
                        </div>
                        <div style={{ marginTop: 8 }}>
                          <Button size="small" onClick={() => setAssetTask(asset)}>
                            以此素材建任务
                          </Button>
                        </div>
                      </div>
                    </article>
                  );
                })
              ) : (
                <div className="empty" style={{ gridColumn: '1 / -1' }}>
                  <InboxOutlined />
                  <strong>没有符合条件的素材</strong>
                  <span>调整类型、商品或关键词再试</span>
                </div>
              )}
            </div>
          )}
        </div>
      </section>

      <footer className="page-foot">
        <span>素材库已接后端 material_asset；任务内 need 匹配请看任务模式的素材库</span>
        <span className="links">
          <Link to="/tasks">商品任务 →</Link>
          <Link to="/rules">平台规则 →</Link>
        </span>
      </footer>

      <AssetTaskModal
        asset={assetTask}
        defaults={{ name: assetTask?.tags?.[1] || assetTask?.product_id, site: 'US', category: 'home' }}
        onClose={() => setAssetTask(null)}
      />
    </div>
  );
}
