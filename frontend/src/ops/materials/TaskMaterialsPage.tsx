import { InboxOutlined, PictureOutlined, ReloadOutlined } from '@ant-design/icons';
import { App, Button, Input, Modal, Segmented, Spin } from 'antd';
import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../api/client';
import { PageHead, siteName } from '../ui';
import AssetTaskModal from './AssetTaskModal';
import { assetTypeLabel, isVideoAsset } from './helpers';
import { ASSET_TYPE_ICON } from './icons';
import { errorText } from '../../error-text';

/* ---------- 任务模式：真实 need + 匹配结果 ---------- */

export default function TaskMaterialsPage({ taskId }: { taskId: string }) {
  const { message } = App.useApp();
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
      message.error(errorText(error, '加载任务素材失败'));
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
      message.error(errorText(error, '确认失败'));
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
      message.error(errorText(error, '驳回失败'));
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
      message.error(errorText(error, '撤销失败'));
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
      message.error(errorText(error, '重跑失败'));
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
