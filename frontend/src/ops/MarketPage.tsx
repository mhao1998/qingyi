import { ReloadOutlined } from '@ant-design/icons';
import {
  Alert,
  App,
  Button,
  Card,
  DatePicker,
  Segmented,
  Select,
  Space,
  Table,
  Tabs,
  Tag,
  Typography,
} from 'antd';
import dayjs, { type Dayjs } from 'dayjs';
import { useEffect, useMemo, useState } from 'react';
import { api } from '../api/client';
import { PageHead, StatGrid } from './ui';
import './ops.css';
import { errorInfo, errorText, type ErrorInfo } from '../error-text';

const SITES = [
  { value: 'th', label: '泰国 th' },
  { value: 'my', label: '马来西亚 my' },
  { value: 'id', label: '印尼 id' },
  { value: 'tw', label: '台湾 tw' },
  { value: 'ph', label: '菲律宾 ph' },
  { value: 'sg', label: '新加坡 sg' },
  { value: 'vn', label: '越南 vn' },
  { value: 'br', label: '巴西 br' },
];

const PERIODS = [
  { label: '天榜', value: 1 },
  { label: '周榜', value: 2 },
  { label: '月榜', value: 3 },
];

const SORTS = [
  { label: '热销榜', value: 1 },
  { label: '飙升榜', value: 2 },
];

const compact = (value: number) => {
  const amount = Number(value || 0);
  if (amount >= 1e9) return `${(amount / 1e9).toFixed(2)}B`;
  if (amount >= 1e6) return `${(amount / 1e6).toFixed(2)}M`;
  if (amount >= 1e3) return `${(amount / 1e3).toFixed(1)}K`;
  return amount.toLocaleString('en-US');
};

const thb = (value: number) => `฿${Number(value || 0).toLocaleString('en-US', { maximumFractionDigits: 0 })}`;

export default function MarketPage() {
  const { message } = App.useApp();
  const [site, setSite] = useState('th');
  const [date, setDate] = useState<Dayjs>(dayjs().subtract(1, 'day'));
  const [categories, setCategories] = useState<any[]>([]);
  const [categoryId, setCategoryId] = useState<number>();
  const [siteRows, setSiteRows] = useState<any[]>([]);
  const [catRows, setCatRows] = useState<any[]>([]);
  const [items, setItems] = useState<any[]>([]);
  const [words, setWords] = useState<any[]>([]);
  const [period, setPeriod] = useState(3);
  const [sortField, setSortField] = useState(1);
  const [loadingBase, setLoadingBase] = useState(false);
  const [loadingRank, setLoadingRank] = useState(false);
  const [error, setError] = useState<ErrorInfo | null>(null);

  const dateStr = date.format('YYYY-MM-DD');

  const categoryNames = useMemo(() => {
    const map = new Map<number, string>();
    categories.forEach((row) => map.set(Number(row.categoryId), String(row.categoryName || '')));
    return map;
  }, [categories]);

  const categoryOptions = useMemo(
    () =>
      categories.map((row) => ({
        value: Number(row.categoryId),
        label: `${row.categoryName} (${row.categoryId})`,
      })),
    [categories],
  );

  const loadBase = async () => {
    setLoadingBase(true);
    setError(null);
    try {
      const [categoryData, overviewData, catData] = await Promise.all([
        api.shopeeCategories(site),
        api.shopeeSiteOverview(site, 7, dateStr),
        api.shopeeCategoryOverview(site, 1, dateStr),
      ]);
      const nextCategories = categoryData.data || [];
      setCategories(nextCategories);
      setSiteRows(overviewData.data || []);
      setCatRows(catData.data || []);
      setCategoryId((current) => {
        if (current && nextCategories.some((row: any) => Number(row.categoryId) === current)) {
          return current;
        }
        return nextCategories.length ? Number(nextCategories[0].categoryId) : undefined;
      });
    } catch (err: any) {
      setError(errorInfo(err, '加载 Shopee 市场数据失败'));
      setCategories([]);
      setSiteRows([]);
      setCatRows([]);
    } finally {
      setLoadingBase(false);
    }
  };

  const loadRankings = async () => {
    if (!categoryId) return;
    setLoadingRank(true);
    try {
      const params = {
        site,
        category_id: categoryId,
        level: 1,
        date: dateStr,
        period,
        sort_field: sortField,
        page_no: 1,
        page_size: 10,
      };
      const [itemData, wordData] = await Promise.all([
        api.shopeeItemRanking(params),
        api.shopeeWordRanking(params),
      ]);
      setItems(itemData.data || []);
      setWords(wordData.data || []);
    } catch (err: any) {
      message.error(errorText(err, '加载榜单失败'));
      setItems([]);
      setWords([]);
    } finally {
      setLoadingRank(false);
    }
  };

  useEffect(() => {
    loadBase();
  }, [site, dateStr]);

  useEffect(() => {
    loadRankings();
  }, [site, categoryId, dateStr, period, sortField]);

  const latest = siteRows[0] || {};
  const stats = [
    { label: '站点 30 天销量', value: compact(latest.sales30day), meta: '件（T+1 账期）' },
    { label: '站点 30 天 GMV', value: `${compact(latest.gmv30day)} ฿`, meta: '泰铢' },
    { label: '在线商品数', value: compact(latest.itemCount), meta: '全站' },
    { label: '活跃店铺数', value: compact(latest.activeShopCount), meta: '全站' },
  ];

  const itemColumns = [
    {
      title: '#',
      width: 50,
      render: (_: unknown, __: any, index: number) => index + 1,
    },
    {
      title: '商品',
      dataIndex: 'itemName',
      render: (value: string, record: any) => (
        <Space>
          {record.itemImg ? (
            <img
              src={record.itemImg}
              alt={value}
              style={{ width: 42, height: 42, borderRadius: 8, objectFit: 'cover' }}
            />
          ) : null}
          <div>
            <div style={{ maxWidth: 380, whiteSpace: 'normal' }}>{value}</div>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {record.shopName} · {record.catName}
            </Typography.Text>
          </div>
        </Space>
      ),
    },
    { title: '价格', dataIndex: 'price', width: 90, render: (value: number) => thb(value) },
    {
      title: '30 天销量',
      dataIndex: 'sales30day',
      width: 110,
      sorter: (a: any, b: any) => Number(a.sales30day) - Number(b.sales30day),
      render: (value: number) => compact(value),
    },
    {
      title: '30 天 GMV',
      dataIndex: 'gmv30day',
      width: 120,
      render: (value: number) => `฿${compact(value)}`,
    },
    { title: '评分', dataIndex: 'ratingStar', width: 80 },
    {
      title: '评论数',
      dataIndex: 'commentCount',
      width: 100,
      render: (value: number) => compact(value),
    },
    {
      title: '链接',
      width: 80,
      render: (_: unknown, record: any) => {
        const path = String(record.itemLocalPath || '');
        // 知虾返回的可能是相对路径；直接当 href 用会开出一个跳到本应用 404 的标签页
        if (/^https?:\/\//i.test(path)) {
          return (
            <a href={path} target="_blank" rel="noreferrer">
              打开
            </a>
          );
        }
        return path ? (
          <Typography.Text type="secondary" title={path}>
            相对路径
          </Typography.Text>
        ) : (
          '—'
        );
      },
    },
  ];

  const wordColumns = [
    {
      title: '#',
      width: 50,
      render: (_: unknown, __: any, index: number) => index + 1,
    },
    {
      title: '热搜词',
      dataIndex: 'word',
      render: (value: string, record: any) => (
        <div>
          <strong>{value}</strong>
          {record.transCn ? (
            <div>
              <Typography.Text type="secondary">{record.transCn}</Typography.Text>
            </div>
          ) : null}
        </div>
      ),
    },
    { title: '搜索指数', dataIndex: 'searchIndex', width: 110, render: (value: number) => compact(value) },
    { title: '30 天销量', dataIndex: 'sales30day', width: 110, render: (value: number) => compact(value) },
    {
      title: '30 天增长',
      dataIndex: 'sales30dayGrowthRate',
      width: 110,
      render: (value: number) => {
        const percent = Number(value || 0);
        return <Tag color={percent >= 0 ? 'green' : 'red'}>{percent.toFixed(2)}%</Tag>;
      },
    },
    { title: '商品数', dataIndex: 'itemCount', width: 90, render: (value: number) => compact(value) },
    { title: '均价', dataIndex: 'itemAveragePrice', width: 100, render: (value: number) => thb(value) },
    { title: '推荐价', dataIndex: 'recPrice', width: 100, render: (value: number) => thb(value) },
  ];

  const catColumns = [
    {
      title: '类目',
      dataIndex: 'categoryName',
      render: (value: string, record: any) => (
        <div>
          <strong>{categoryNames.get(Number(record.categoryId)) || value}</strong>
          <div>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {value} · {record.categoryId}
            </Typography.Text>
          </div>
        </div>
      ),
    },
    {
      title: '30 天销量',
      dataIndex: 'sales30day',
      width: 120,
      sorter: (a: any, b: any) => Number(a.sales30day) - Number(b.sales30day),
      render: (value: number) => compact(value),
    },
    {
      title: '30 天 GMV',
      dataIndex: 'gmv30day',
      width: 120,
      render: (value: number) => `฿${compact(value)}`,
    },
    { title: '商品数', dataIndex: 'itemCount', width: 100, render: (value: number) => compact(value) },
    {
      title: '动销商品数',
      dataIndex: 'activeItemCount',
      width: 110,
      render: (value: number) => compact(value),
    },
    { title: '店铺数', dataIndex: 'shopCount', width: 100, render: (value: number) => compact(value) },
    { title: '均价', dataIndex: 'avgPrice', width: 100, render: (value: number) => thb(value) },
  ];

  return (
    <>
      <PageHead
        eyebrow="SHOPEE MARKET · ZHIXIA"
        title="市场洞察"
        sub="站点大盘、类目规模、商品榜单与热搜词，用于选品判断和关键词提炼。"
        actions={
          <Space wrap>
            <Select value={site} options={SITES} style={{ width: 130 }} onChange={setSite} />
            <DatePicker
              value={date}
              allowClear={false}
              onChange={(value) => value && setDate(value)}
              disabledDate={(current) => current && current >= dayjs().startOf('day')}
            />
            <Button icon={<ReloadOutlined />} loading={loadingBase} onClick={loadBase}>
              刷新
            </Button>
          </Space>
        }
      />

      {error ? (
        <Alert
          type={error.degraded ? 'warning' : 'error'}
          showIcon
          style={{ marginBottom: 12 }}
          message={error.degraded ? '知虾数据源暂不可用，已切换为降级模式' : '市场数据加载失败'}
          description={
            <Space direction="vertical" size={4}>
              <span>{error.message}</span>
              <span className="muted">
                {error.degraded
                  ? '恢复路径：在后端 .env 配置有效的 YF_ZHIXIA_API_KEY（或充值知虾积分）后，点击右上角刷新重试。'
                  : '请检查后端 8010 是否正常，或稍后重试。'}
              </span>
            </Space>
          }
        />
      ) : null}

      <StatGrid items={stats} />

      <Card
        size="small"
        style={{ marginTop: 12 }}
        title={
          <Space wrap>
            <span>类目榜单</span>
            <Select
              value={categoryId}
              options={categoryOptions}
              style={{ width: 260 }}
              loading={loadingBase}
              onChange={setCategoryId}
              showSearch
              optionFilterProp="label"
            />
            <Segmented value={period} options={PERIODS} onChange={(value) => setPeriod(Number(value))} />
            <Segmented value={sortField} options={SORTS} onChange={(value) => setSortField(Number(value))} />
            <Tag color="blue">账期 {dateStr}</Tag>
          </Space>
        }
      >
        <Tabs
          items={[
            {
              key: 'items',
              label: `商品榜单（${items.length}）`,
              children: (
                <Table
                  size="small"
                  rowKey="itemId"
                  loading={loadingRank}
                  dataSource={items}
                  columns={itemColumns}
                  pagination={false}
                  scroll={{ x: 1100 }}
                />
              ),
            },
            {
              key: 'words',
              label: `热搜词榜单（${words.length}）`,
              children: (
                <Table
                  size="small"
                  rowKey="word"
                  loading={loadingRank}
                  dataSource={words}
                  columns={wordColumns}
                  pagination={false}
                  scroll={{ x: 900 }}
                />
              ),
            },
            {
              key: 'categories',
              label: '一级类目大盘',
              children: (
                <Table
                  size="small"
                  rowKey="categoryId"
                  loading={loadingBase}
                  dataSource={catRows}
                  columns={catColumns}
                  pagination={{ pageSize: 10 }}
                  scroll={{ x: 900 }}
                />
              ),
            },
          ]}
        />
      </Card>

      <Typography.Paragraph type="secondary" style={{ marginTop: 12, fontSize: 12 }}>
        数据来源：知虾（zhixia）Shopee 离线库，通常 T+1 更新；GMV 单位为当地货币。榜单每页最多 10 条。
      </Typography.Paragraph>
    </>
  );
}
