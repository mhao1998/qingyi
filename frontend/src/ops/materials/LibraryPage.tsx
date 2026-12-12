import { InboxOutlined, PictureOutlined, ReloadOutlined } from '@ant-design/icons';
import { Button, Input, Segmented, Select, Space, Spin } from 'antd';
import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../api/client';
import { PageHead } from '../ui';
import AssetTaskModal from './AssetTaskModal';
import MockMaterialsPage from './MockMaterialsPage';
import { assetTypeLabel, isVideoAsset } from './helpers';
import { ASSET_TYPE_ICON } from './icons';

export default function LibraryPage() {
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
