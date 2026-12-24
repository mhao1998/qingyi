import {
  InboxOutlined,
  PlusOutlined,
  ReloadOutlined,
  SearchOutlined,
} from '@ant-design/icons';
import {
  Alert,
  App,
  Button,
  Card,
  Descriptions,
  Drawer,
  Input,
  Modal,
  Progress,
  Segmented,
  Select,
  Space,
  Table,
  Tag,
  Typography,
} from 'antd';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import { useProduct } from '../product-context';
import { money, PageHead, ProductThumb, siteName, StatGrid, StatusTag } from './ui';
import './ops.css';
import { errorText } from '../error-text';

const DATA = window.YF_DATA;
const STORE = window.YF_STORE;

export default function SelectionPage() {
  const { message } = App.useApp();
  const { setProduct } = useProduct();
  const navigate = useNavigate();
  const [creatingId, setCreatingId] = useState<string>();
  const [cnProducts, setCnProducts] = useState<any[]>([]);
  const [pricezaProducts, setPricezaProducts] = useState<any[]>(() => window.YF_DATA.realProducts || []);
  const combined = useMemo(() => {
    const seen = new Set<string>();
    return [...pricezaProducts, ...cnProducts].filter((item) => {
      if (seen.has(item.id)) return false;
      seen.add(item.id);
      return true;
    });
  }, [pricezaProducts, cnProducts]);
  const isReal = combined.length > 0;
  const baseProducts: any[] = isReal ? combined : DATA.products;
  const categories: string[] = Array.from(new Set(baseProducts.map((item: any) => item.category)));
  const sites: any[] = Array.from(
    new Map(baseProducts.map((item: any) => [item.site, { code: item.site, label: siteName(item.site) }])).values(),
  );
  const [governance, setGovernance] = useState<any>(window.YF_DATA.realMeta || {});
  const [refreshing, setRefreshing] = useState(false);
  const [site, setSite] = useState('ALL');
  const [category, setCategory] = useState('ALL');
  const [keyword, setKeyword] = useState('');
  const [sales, setSales] = useState('ALL');
  const [selectedRowKeys, setSelectedRowKeys] = useState<React.Key[]>([]);
  const [active, setActive] = useState<any>(null);
  const [collectOpen, setCollectOpen] = useState(false);
  const [collectSite, setCollectSite] = useState('TH');
  const [collectKeyword, setCollectKeyword] = useState(isReal ? 'กล่องเก็บของ' : 'storage box');
  const [collectSource, setCollectSource] = useState<'shopee' | 'priceza'>('shopee');
  const [collectCategory, setCollectCategory] = useState('家居收纳');
  const [shopeeCategories, setShopeeCategories] = useState<any[]>([]);
  const [collectShopeeCategoryId, setCollectShopeeCategoryId] = useState<number>();
  const [collecting, setCollecting] = useState(false);
  const [queuedIds, setQueuedIds] = useState<Set<string>>(new Set());

  const loadPriceza = useCallback(async () => {
    const data = await api.listCandidates({ site: 'TH', limit: 1000 });
    setPricezaProducts(data.products || []);
    if (data.meta) setGovernance(data.meta);
  }, []);

  const loadCandidates = useCallback(() => Promise.all([
    loadPriceza(),
    api.getCnCandidates().then((data) => setCnProducts(data.products || [])),
    api.listQualificationQueue().then((data) => {
      setQueuedIds(new Set((data.queue || []).map((row) => row.candidate_id)));
    }),
  ]), [loadPriceza]);

  useEffect(() => {
    void loadCandidates().catch(() => undefined);
  }, [loadCandidates]);

  const refresh = async () => {
    setRefreshing(true);
    try {
      await loadCandidates();
      message.success('已刷新候选池');
    } catch (error: any) {
      message.error(errorText(error, '刷新候选池失败'));
    } finally {
      setRefreshing(false);
    }
  };

  useEffect(() => {
    if (!collectOpen || shopeeCategories.length) return;
    api.shopeeCategories('th', 'zh-CN')
      .then((data) => {
        const rows = data.data || [];
        setShopeeCategories(rows);
        if (rows.length) setCollectShopeeCategoryId((current) => current || Number(rows[0].categoryId));
      })
      .catch(() => setShopeeCategories([]));
  }, [collectOpen, shopeeCategories.length]);

  const products = baseProducts;

  const statusOf = (product: any) => {
    if (!isReal) {
      const decision = STORE.getDecisions()[product.id];
      if (decision?.status === 'approved') return '已通过';
      if (decision?.status === 'rejected') return '已驳回';
      if (STORE.getQueue().some((entry: any) => entry.productId === product.id)) return '准入中';
      return product.status;
    }
    if (product.decision_status === 'approved') return '已通过';
    if (product.decision_status === 'rejected') return '已驳回';
    if (product.task_id) return '已建任务';
    if (product.queued || queuedIds.has(product.id)) return '准入中';
    return product.status || '待准入';
  };

  const filtered = useMemo(() => {
    return products.filter((product: any) => {
      if (site !== 'ALL' && product.site !== site) return false;
      if (category !== 'ALL' && product.category !== category) return false;
      if (sales !== 'ALL' && (product.monthly_sales ?? 0) < Number(sales)) return false;
      if (keyword) {
        const key = keyword.toLowerCase();
        return `${product.title} ${product.shop} ${(product.keywords || []).join(' ')}`
          .toLowerCase()
          .includes(key);
      }
      return true;
    });
  }, [products, site, category, keyword, sales]);

  const queuedCount = isReal
    ? products.filter((product: any) => queuedIds.has(product.id) || product.queued).length
    : STORE.getQueue().filter((entry: any) => products.some((product: any) => product.id === entry.productId)).length;
  const thCount = products.filter((p: any) => p.site === 'TH').length;
  const cnCount = products.filter((p: any) => p.site === 'CN').length;
  const selectedProducts = products.filter((p: any) => selectedRowKeys.includes(p.id));
  const allCnSelected = selectedProducts.length > 0 && selectedProducts.every((p: any) => p.site === 'CN');

  const submit = async (ids: string[]) => {
    const allowed = ids.filter((id) => baseProducts.find((item: any) => item.id === id)?.site !== 'CN');
    if (!allowed.length) {
      message.info('国内候选的三关（CNY 成本 / 国内平台规则）还没接，暂不进入准入队列');
      return;
    }
    if (!isReal) {
      const added = STORE.enqueue(allowed);
      if (!added) {
        message.warning('所选商品已在准入队列中');
        return;
      }
      message.success(`已提交 ${added} 个商品到准入队列`);
      setSelectedRowKeys([]);
      setActive(null);
      return;
    }
    try {
      const result = await api.enqueueCandidates(allowed);
      if (result.missing?.length) {
        message.warning(`${result.missing.length} 个候选不在后端候选池，已跳过`);
      }
      if (!result.added) {
        message.warning('所选商品已在准入队列中');
        return;
      }
      setQueuedIds((prev) => {
        const next = new Set(prev);
        allowed.forEach((id) => next.add(id));
        return next;
      });
      message.success(`已提交 ${result.added} 个商品到准入队列`);
      setSelectedRowKeys([]);
      setActive(null);
    } catch (error: any) {
      message.error(errorText(error, '提交准入失败'));
    }
  };

  const openCandidate = (record: any) => {
    setActive(record);
    setProduct({
      candidateId: record.id,
      name: record.title,
      site: record.site,
      category: record.category,
      stage: 'candidate',
    });
  };

  const createTaskFromCandidate = async (record: any) => {
    if (isReal && record.decision_status !== 'approved') {
      message.warning('该候选还没通过合格判定，先去判定三关');
      navigate(`/qualification?product=${encodeURIComponent(record.id)}`);
      return;
    }
    setCreatingId(record.id);
    try {
      const task = isReal
        ? await api.promoteCandidate(record.id)
        : await api.createTask({
            candidate_id: record.id,
            platform: record.site === 'CN' ? 'shopee' : 'tiktok_shop',
            site: record.site,
            locale: record.site === 'CN' ? 'zh-CN' : 'th-TH',
            category: record.category,
            mode: 'NEW_PRODUCT',
            product_name: record.title,
          });
      if (!isReal) {
        await api.runTask(task.id);
      }
      setProduct({
        candidateId: record.id,
        taskId: task.id,
        name: record.title,
        site: record.site,
        category: record.category,
        stage: 'task',
      });
      message.success('已从候选创建任务，进入内容生产');
      navigate(`/tasks/${task.id}`);
    } catch (error: any) {
      if (error?.response?.status === 409) {
        message.warning('该候选还没通过合格判定，先去判定三关');
        navigate(`/qualification?product=${encodeURIComponent(record.id)}`);
        return;
      }
      message.error(errorText(error, '从候选创建任务失败'));
    } finally {
      setCreatingId(undefined);
    }
  };

  const columns: any[] = [
    {
      title: '商品',
      dataIndex: 'title',
      width: 360,
      render: (_: any, record: any) => (
        <div className="ops-product-cell">
          <ProductThumb item={record} />
          <div>
            <div className="ops-product-title">{record.title}</div>
            <div className="ops-product-meta">
              <span className="ops-mono">{record.itemid}</span> · {record.shop} · {record.source || 'Priceza'} {record.confidence ? `${record.confidence} 级` : ''}
            </div>
          </div>
        </div>
      ),
    },
    {
      title: '站点',
      dataIndex: 'site',
      width: 90,
      render: (value: string) => <Tag color="blue">{value}</Tag>,
    },
    { title: '类目', dataIndex: 'category', width: 110 },
    {
      title: '价格',
      dataIndex: 'price',
      width: 110,
      render: (value: number, record: any) => (
        <div>
          <strong>{money(value, record.currency)}</strong>
          <div className="ops-mono">{record.price_local}</div>
        </div>
      ),
    },
    {
      title: '月销',
      dataIndex: 'monthly_sales',
      width: 90,
      sorter: (a: any, b: any) => (a.monthly_sales ?? -1) - (b.monthly_sales ?? -1),
      render: (value: number | null) => (value == null ? '—' : value.toLocaleString()),
    },
    {
      title: '评分',
      dataIndex: 'rating',
      width: 90,
      render: (value: number | null, record: any) => (
        <div>
          <strong>{value == null ? '—' : value.toFixed(1)}</strong>
          <div className="ops-mono">{record.reviews == null ? '未采集' : `${record.reviews.toLocaleString()} 评价`}</div>
        </div>
      ),
    },
    {
      title: isReal ? '预评分' : '准入分',
      dataIndex: 'admission',
      width: 130,
      sorter: (a: any, b: any) => (a.admission ?? -1) - (b.admission ?? -1),
      render: (value: number | null) =>
        value == null ? (
          <Tag>未评分</Tag>
        ) : (
          <Progress
            percent={value}
            size="small"
            strokeColor={value >= 80 ? '#1f7a5c' : value >= 70 ? '#b7791f' : '#b23b3b'}
            format={(percent) => `${percent}`}
          />
        ),
    },
    {
      title: '状态',
      width: 100,
      render: (_: any, record: any) => <StatusTag status={statusOf(record)} />,
    },
    {
      title: '操作',
      width: 230,
      render: (_: any, record: any) => {
        const status = statusOf(record);
        const queued = ['准入中', '已通过', '已驳回', '已建任务'].includes(status);
        const isCnRow = record.site === 'CN';
        const approved = isReal
          ? record.decision_status === 'approved'
          : STORE.getDecisions()[record.id]?.status === 'approved';
        return (
          <Space size={4}>
            <Button type="link" size="small" onClick={() => openCandidate(record)}>查看</Button>
            <Button type="link" size="small" danger disabled={queued || isCnRow} onClick={() => submit([record.id])}>
              {queued ? '已入队' : isCnRow ? '未接三关' : '准入'}
            </Button>
            {record.task_id ? (
              <Button type="link" size="small" onClick={() => navigate(`/tasks/${record.task_id}`)}>任务</Button>
            ) : approved ? (
              <Button
                type="link"
                size="small"
                loading={creatingId === record.id}
                onClick={() => createTaskFromCandidate(record)}
              >
                建任务
              </Button>
            ) : (
              <Button
                type="link"
                size="small"
                onClick={() => navigate(`/qualification?product=${encodeURIComponent(record.id)}`)}
              >
                去判定
              </Button>
            )}
          </Space>
        );
      },
    },
  ];

  const collect = async () => {
    const keyword = collectKeyword.trim();
    if (collectSource === 'priceza' && !keyword) {
      message.warning('请输入关键词');
      return;
    }
    setCollecting(true);
    try {
      let result: any;
      if (collectSource === 'shopee') {
        if (!collectShopeeCategoryId) {
          message.warning('请选择 Shopee 类目');
          return;
        }
        const category = shopeeCategories.find(
          (item: any) => Number(item.categoryId) === collectShopeeCategoryId,
        );
        result = await api.collectCandidates({
          site: 'th',
          mode: 'shopee_category',
          category: category?.categoryName || '',
          category_id: collectShopeeCategoryId,
          level: 1,
          limit: 10,
        });
      } else {
        result = await api.collectCandidates({
          site: collectSite,
          mode: 'keyword',
          keywords: [keyword],
          category: collectCategory,
        });
      }
      await loadPriceza();
      setSite('TH');
      setCollectOpen(false);
      message.success(
        `采集完成：新增 ${result.added} 个，去重 ${result.deduped ?? 0} 个 · 快照 ${result.snapshot_id || '—'}（v${result.version ?? 1}），当前共 ${result.total} 个`,
      );
    } catch (error: any) {
      message.error(errorText(error, '采集失败'));
    } finally {
      setCollecting(false);
    }
  };

  const [showRules, setShowRules] = useState(false);
  const median = Number(governance.median_price);
  const ratio = active?.price > 0 && median > 0 ? active.price / median : null;
  const rules = active
    ? [
        ['月销 ≥ 300', active.monthly_sales == null ? 'pending' : active.monthly_sales >= 300 ? 'pass' : 'fail', active.monthly_sales == null ? '未采集' : `${active.monthly_sales.toLocaleString()} 件`],
        ['评分 ≥ 4.5', active.rating == null ? 'pending' : active.rating >= 4.5 ? 'pass' : 'fail', active.rating == null ? '未采集' : active.rating.toFixed(1)],
        isReal
          ? ['同类中位价 0.4–2.5 倍', ratio != null && ratio >= 0.4 && ratio <= 2.5 ? 'pass' : 'pending', ratio == null ? '待核实' : ratio.toFixed(2) + ' 倍']
          : ['准入分 ≥ 75', active.admission == null ? 'pending' : active.admission >= 75 ? 'pass' : 'fail', String(active.admission ?? '未采集')],
        [isReal ? '价格带 450–800 THB' : '价格带匹配', !active.price_band ? 'pending' : active.price_band === '合适' ? 'pass' : isReal && (active.price_band === '中低' || active.price_band === '中高') ? 'pending' : 'fail', active.price_band || '未采集'],
        ['IP 风险低', active.ip_risk == null ? 'pending' : active.ip_risk ? 'fail' : 'pass', active.ip_risk == null ? '未采集' : active.ip_risk ? `高风险：${active.brand_word_hit || ''}` : '低风险'],
      ]
    : [];

  return (
    <div className="ops-page">
      <Modal open={showRules} title="我的选品规则" footer={null} onCancel={() => setShowRules(false)} width={720}>
        <Alert type="info" showIcon message={isReal ? '当前为采集数据 · 泰国按 Priceza 判定，国内商品暂未接入三关' : '当前为模拟数据 · 仅供演示'} />
        <Typography.Title level={5}>01　筛选候选商品</Typography.Title>
        <Descriptions bordered size="small" column={1}>
          <Descriptions.Item label="需求">月销 ≥ 300 件，评分 ≥ 4.5。缺少数据时待核实。</Descriptions.Item>
          <Descriptions.Item label="模拟商品">准入分 ≥ 75，价格带为「合适」，IP 风险低。</Descriptions.Item>
          <Descriptions.Item label="泰国 Priceza">目标价 450–800 THB，售价为候选池中位价的 0.4–2.5 倍，未命中品牌词。中低、中高价格带或倍数越界需复核。</Descriptions.Item>
        </Descriptions>
        <Typography.Title level={5}>02　泰国候选如何排序</Typography.Title>
        <p>基础 50 分 · 价格带合适 +20，中低或中高 +10，偏低 +0，偏高 −10。</p>
        <p>至少两家报价 +5 · 标题含 พับ 或 เก็บของ +10 · 有图 +5 · 命中品牌词 −25。</p>
        <p>预评分限制在 5–95，仅用于初筛排序。实际准入以「合格判定」结果为准。</p>
        <Typography.Title level={5}>03　选品准入 → 素材合格 → 上架合规</Typography.Title>
        <p>点击候选商品的「查看」逐项对照实测值。模拟达人匹配不会放行任何关卡。</p>
      </Modal>
      <PageHead
        eyebrow="SELECTION INTAKE"
        title="选品采集池"
        sub="统一管理多站点候选商品，支持按类目、关键词与销量筛选。"
        actions={
          <>
            <Button onClick={() => setShowRules(true)}>我的选品规则</Button>
            <Button icon={<ReloadOutlined />} loading={refreshing} disabled={collecting} onClick={refresh}>刷新</Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={() => setCollectOpen(true)}>采集新商品</Button>
          </>
        }
      />

      {!isReal ? (
        <Alert
          style={{ marginBottom: 14 }}
          type="warning"
          showIcon
          message="当前使用本地 Shopee 快照，知虾 MCP 授权完成后替换真实商品图与字段"
          description="数据字段已按知虾结构预留：商品 ID、价格、月销、历史销量、评分、评价数、店铺、站点、类目、关键词、7 日趋势。"
          action={<Button size="small" onClick={() => message.info('请在插件授权中完成知虾 API Key 配置')}>查看说明</Button>}
        />
      ) : null}

      {isReal ? (
        <Card size="small" style={{ marginBottom: 14 }}>
          <Space wrap size={6}>
            <Tag color="geekblue">快照 {governance.snapshot_id || 'snap_local'}</Tag>
            <Tag>v{governance.version ?? 1}</Tag>
            <Tag>去重键 {governance.governance?.dedup_key || 'itemid'}</Tag>
            {(governance.governance?.source_breakdown || []).map((item: any) => {
              const confidence = Object.entries(item.confidence || {})
                .map(([level, count]) => `${level} 级 ${count}`)
                .join(' / ');
              return (
                <Tag key={item.source_type} color={item.source_type === 'zhixia_shopee' ? 'blue' : 'default'}>
                  {item.label} {item.count} 条{confidence ? ` · ${confidence}` : ''}
                </Tag>
              );
            })}
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              最近采集 {governance.updated_at || governance.fetched_at || '—'}
            </Typography.Text>
          </Space>
        </Card>
      ) : null}

      <StatGrid
        items={[
          { label: '候选商品', value: products.length, suffix: '个', meta: isReal ? '泰国 + 中国两个站点' : '覆盖 6 个 Shopee 站点' },
          { label: '泰国站', value: thCount, suffix: '条', meta: '泰国候选 · 可走准入' },
          { label: '中国站', value: cnCount, suffix: '条', meta: '国内候选 · 准入待接' },
          { label: '准入队列', value: queuedCount, suffix: '个', meta: '可在合格判定中心查看' },
        ]}
      />

      <Card
        title="候选商品"
        extra={
          <Space size={4}>
            <Tag color="green">泰国 Priceza</Tag>
            <Tag color="blue">中国 苏宁</Tag>
          </Space>
        }
        style={{ marginBottom: 14 }}
      >
        <Space wrap style={{ marginBottom: 12 }}>
          <Segmented
            value={site}
            onChange={(value) => setSite(String(value))}
            options={[{ label: '全部站点', value: 'ALL' }].concat(
              sites.map((item: any) => ({ label: item.label, value: item.code })),
            )}
          />
          <Select
            value={category}
            style={{ width: 140 }}
            onChange={setCategory}
            options={[{ value: 'ALL', label: '全部类目' }].concat(
              categories.map((item: string) => ({ value: item, label: item })),
            )}
          />
          {site !== 'CN' ? (
            <Select
              value={sales}
              style={{ width: 140 }}
              onChange={setSales}
              options={[
                { value: 'ALL', label: '全部月销' },
                { value: '1000', label: '月销 ≥ 1,000' },
                { value: '3000', label: '月销 ≥ 3,000' },
                { value: '5000', label: '月销 ≥ 5,000' },
              ]}
            />
          ) : null}
          <Input
            allowClear
            prefix={<SearchOutlined />}
            placeholder="搜索商品 / 店铺 / 关键词"
            style={{ width: 240 }}
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
          />
          <Button
            icon={<InboxOutlined />}
            disabled={!selectedRowKeys.length || allCnSelected}
            onClick={() => submit(selectedRowKeys.map(String))}
          >
            {allCnSelected ? '国内三关未接' : `批量准入（${selectedRowKeys.length}）`}
          </Button>
        </Space>

        <Table
          rowKey="id"
          size="middle"
          columns={columns}
          dataSource={filtered}
          scroll={{ x: 1100 }}
          rowSelection={{ selectedRowKeys, onChange: setSelectedRowKeys }}
          pagination={{ pageSize: 8, showSizeChanger: false }}
        />
      </Card>

      <Drawer
        width={480}
        open={!!active}
        onClose={() => setActive(null)}
        title={active?.title}
        extra={active ? <StatusTag status={statusOf(active)} /> : null}
      >
        {active ? (
          <>
            <div style={{ display: 'flex', gap: 12, marginBottom: 14 }}>
              <ProductThumb item={active} size={72} />
              <div>
                <Typography.Text type="secondary">
                  {active.itemid} · {active.shop} · 更新于 {active.updated}
                </Typography.Text>
                <div style={{ marginTop: 6 }}>
                  <Tag color="blue">{siteName(active.site)}</Tag>
                  <Tag>{active.category}</Tag>
                </div>
                {!active.image ? (
                  <div style={{ marginTop: 6, fontSize: 11, color: '#8a948e' }}>
                    {isReal ? 'Priceza 卡片未提供图片，前端用字母占位' : '商品图待知虾授权后接入；当前为占位块'}
                  </div>
                ) : null}
              </div>
            </div>
            <Descriptions column={2} size="small" bordered>
              <Descriptions.Item label="价格">{money(active.price, active.currency)} / {active.price_local}</Descriptions.Item>
              <Descriptions.Item label="月销 / 累计">
                {active.monthly_sales == null ? '未采集' : active.monthly_sales.toLocaleString()} / {active.historical_sold == null ? '未采集' : active.historical_sold.toLocaleString()}
              </Descriptions.Item>
              <Descriptions.Item label="评分 / 评价">
                {active.rating == null ? '未采集' : active.rating.toFixed(1)} / {active.reviews == null ? '未采集' : active.reviews.toLocaleString()}
              </Descriptions.Item>
              <Descriptions.Item label="店铺">{active.shop}</Descriptions.Item>
              <Descriptions.Item label="数据源">{active.source} · 置信度 {active.confidence || '—'}</Descriptions.Item>
              <Descriptions.Item label="抓取时间">{active.fetched_at || '—'}</Descriptions.Item>
              <Descriptions.Item label="原始页面" span={2}>
                <a href={active.source_url} target="_blank" rel="noreferrer">
            {active.site === 'CN' ? '苏宁商品页' : 'Priceza 采集页'}
          </a>
                {active.url ? <> · <a href={active.url} target="_blank" rel="noreferrer">商品页</a></> : null}
              </Descriptions.Item>
            </Descriptions>
            <Typography.Title level={5} style={{ marginTop: 18 }}>选品规则对照</Typography.Title>
            <Space wrap>
              <Button onClick={() => setShowRules(true)}>我的选品规则</Button>
              <Button type="primary" onClick={() => navigate('/creators')}>匹配达人（模拟）</Button>
            </Space>
            {active.site === 'CN' ? <p>国内商品尚未接入准入判定。</p> :
              <p>{isReal ? '泰国初筛 · 预评分仅用于排序' : '模拟初筛'} · 通过 {rules.filter(r => r[1] === 'pass').length} / {rules.length}</p>}
            {active.site !== 'CN' && rules.map((rule: any) => (
              <div key={rule[0]} style={{ display: 'flex', justifyContent: 'space-between', padding: '7px 0', borderBottom: '1px dashed #eee9de', fontSize: 12 }}>
                <span>
                  <Tag color={rule[1] === 'pass' ? 'green' : rule[1] === 'fail' ? 'red' : 'gold'}>
                    {rule[1] === 'pass' ? '通过' : rule[1] === 'fail' ? '不通过' : '待核实'}
                  </Tag>
                  {rule[0]}
                </span>
                <span className="ops-mono">{rule[2]}</span>
              </div>
            ))}
            <Typography.Title level={5} style={{ marginTop: 18 }}>关键词</Typography.Title>
            <Space wrap>{(active.keywords || []).map((key: string) => <Tag key={key}>{key}</Tag>)}</Space>
            <Typography.Title level={5} style={{ marginTop: 18 }}>7 日趋势</Typography.Title>
            <div className="ops-mono">{(active.trend && active.trend.length) ? active.trend.join(' → ') : '未采集'}</div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 24 }}>
              <Button
                type="primary"
                disabled={['准入中', '已通过', '已驳回'].includes(statusOf(active))}
                onClick={() => submit([active.id])}
              >
                发起准入
              </Button>
            </div>
          </>
        ) : null}
      </Drawer>

      <Modal
        title="采集新商品"
        open={collectOpen}
        onCancel={() => setCollectOpen(false)}
        onOk={collect}
        okText={collecting ? '采集中…' : '开始采集'}
        confirmLoading={collecting}
      >
        <Space direction="vertical" style={{ width: '100%' }}>
          <Segmented
            block
            value={collectSource}
            onChange={(value) => setCollectSource(value as 'shopee' | 'priceza')}
            options={[
              { label: 'Shopee 类目榜（知虾）', value: 'shopee' },
              { label: 'Priceza 关键词', value: 'priceza' },
            ]}
          />
          {collectSource === 'shopee' ? (
            <>
              <Select
                style={{ width: '100%' }}
                value={collectShopeeCategoryId}
                onChange={setCollectShopeeCategoryId}
                showSearch
                optionFilterProp="label"
                placeholder="选择 Shopee 一级类目"
                options={shopeeCategories.map((item: any) => ({
                  value: Number(item.categoryId),
                  label: `${item.categoryName}（${item.categoryId}）`,
                }))}
              />
              <Alert
                type="info"
                showIcon
                message="从知虾拉取该一级类目的月榜 Top10 商品，带 30 天销量、评分和评论数。"
                description="数据为 Shopee T+1 口径，按 itemid 去重合并到候选池。"
              />
            </>
          ) : (
            <>
              <Select
                style={{ width: '100%' }}
                value={collectSite}
                onChange={setCollectSite}
                options={[{ value: 'TH', label: '泰国 TH（Priceza）' }]}
              />
              <Input
                value={collectKeyword}
                onChange={(event) => setCollectKeyword(event.target.value)}
                placeholder="关键词，例如 กล่องเก็บของ / storage box"
              />
              <Alert
                type="warning"
                showIcon
                message="实时抓取 Priceza 公开搜索页，目标站点网络不稳定时可能超时。"
                description="超时不会影响已有候选；可改用 Shopee 类目榜采集。"
              />
            </>
          )}
        </Space>
      </Modal>
    </div>
  );
}
