import {
  AmazonOutlined,
  CheckCircleOutlined,
  DownloadOutlined,
  ExperimentOutlined,
  ReloadOutlined,
  ThunderboltOutlined,
  UploadOutlined,
} from '@ant-design/icons';
import {
  Alert,
  AutoComplete,
  Button,
  Card,
  Checkbox,
  Divider,
  Input,
  InputNumber,
  Segmented,
  Select,
  Space,
  Statistic,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
} from 'antd';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { downloadUrl } from '../download';
import { errorText } from '../error-text';
import { PageHead } from './ui';
import './ops.css';

const { Text } = Typography;
const STORE = window.YF_STORE;

type AmazonView = 'package' | 'inventory' | 'history';

type FormState = {  product_name: string;
  category: string;
  brand: string;
  target_price: number;
  target_user: string;
  usage_scenarios: string[];
  selling_points: string[];
  specs: Record<string, string>;
  keywords: string[];
  competitor_titles: string[];
  reviews: any[];
  ads: Record<string, number>;
  gtin: string;
  manufacturer: string;
  country_of_origin: string;
  certification: string;
};

const REVIEW_TEMPLATE = 'rating,title,body\n5,Great,Holds all my blankets\n2,Flimsy,The sides cave in\n1,Damaged,Corner was cracked\n';
const ADS_TEMPLATE = 'impressions,clicks,orders,spend,sales\n60000,480,24,120,719.76\n60000,480,24,120,719.76\n';
const INVENTORY_TEMPLATE = 'sku,on_hand,inbound,units_sold_30d,lead_time_days,safety_days,moq,pack_size\nBOX-60L,100,50,900,20,10,100,50\n';

const IMAGE_SOURCE_LABEL: Record<string, string> = {
  taobao: '淘宝',
  douyin: '抖音',
  '1688': '1688',
  priceza: 'Priceza',
  supplier: '供应商',
  upload: '本地上传',
  other: '其他',
};

const AMAZON_CATEGORIES = [
  'Home & Kitchen > Storage & Organization',
  'Home & Kitchen > Furniture',
  'Home & Kitchen > Kitchen & Dining',
  'Electronics > Accessories & Supplies',
  'Pet Supplies > Dogs',
  'Beauty & Personal Care',
  'Sports & Outdoors',
  'Tools & Home Improvement',
];

const THB_TO_USD = 0.028;
const CATEGORY_MAP: Record<string, string> = {
  家居收纳: 'Home & Kitchen > Storage & Organization',
  家居家具: 'Home & Kitchen > Furniture',
  厨房用品: 'Home & Kitchen > Kitchen & Dining',
  消费电子: 'Electronics > Accessories & Supplies',
  宠物用品: 'Pet Supplies > Dogs',
  小家电: 'Home & Kitchen > Kitchen & Dining',
};

function taskAmazonCategory(brief: any, task: any): string {
  const direct = CATEGORY_MAP[String(brief?.category || '')];
  if (direct) return direct;
  const fallback = String(task?.category || '').toLowerCase();
  if (fallback === 'home') return 'Home & Kitchen > Storage & Organization';
  return '';
}

const FALLBACK: FormState = {
  product_name: 'Self-Cleaning Slicker Brush for Dogs',
  category: 'Pet Supplies > Dogs',
  brand: 'PawCare',
  target_price: 24.99,
  target_user: 'dog owners with double-coated and long-haired breeds',
  usage_scenarios: ['daily grooming', 'shedding season', 'home cleanup'],
  selling_points: [
    'SELF-CLEANING: push the button and the bristles retract for easy hair removal',
    'REMOVES LOOSE FUR: fine bent bristles catch shedding hair before it reaches furniture',
    'GENTLE ON SKIN: rounded tips glide over the coat without scratching',
    'NON-SLIP HANDLE: ergonomic rubber grip keeps the brush steady during grooming',
    'WORKS ON ALL COAT TYPES: short, medium, and long hair for dogs and cats',
  ],
  specs: {
    'Bristle type': 'Fine bent wire',
    Handle: 'Non-slip rubber',
    Weight: '180g',
    Size: '19 x 7 cm',
    'Coat types': 'Short, medium, long',
  },
  keywords: [
    'dog brush',
    'slicker brush for dogs',
    'pet grooming brush',
    'deshedding brush',
    'dog hair remover',
    'cat brush',
    'self cleaning slicker brush',
    'puppy brush',
    'grooming tool for dogs',
    'pet supplies',
  ],
  competitor_titles: [],
  reviews: [],
  ads: { impressions: 120000, clicks: 960, orders: 48, spend: 240, sales: 1439.52 },
  gtin: '',
  manufacturer: 'PawCare',
  country_of_origin: 'China',
  certification: 'CE',
};

function parseLines(text: string): string[] {
  return text.split('\n').map((line) => line.trim()).filter(Boolean);
}

function parseSpecs(text: string): Record<string, string> {
  const specs: Record<string, string> = {};
  parseLines(text).forEach((line) => {
    const index = line.indexOf(':');
    if (index > 0) specs[line.slice(0, index).trim()] = line.slice(index + 1).trim();
  });
  return specs;
}

function specText(specs: Record<string, string>): string {
  return Object.entries(specs).map(([key, value]) => `${key}: ${value}`).join('\n');
}

function candidateDraftText(candidate: any): { selling: string; specs: string } {
  const sales = candidate.monthly_sales == null ? '未采集' : `${Number(candidate.monthly_sales).toLocaleString()} 件/月`;
  const rating = candidate.rating == null ? '未采集' : Number(candidate.rating).toFixed(1);
  const reviews = candidate.reviews == null ? '未采集' : `${Number(candidate.reviews).toLocaleString()} 条`;
  const selling = [
    `市场表现: 近 30 天销量 ${sales}，评分 ${rating}，评论 ${reviews}`,
    `价格定位: ฿${candidate.price}，泰国站${candidate.price_band || '价格带待补'}`,
    `使用场景: ${candidate.category || '家居'}，适合小户型与租房收纳（类目推断）`,
    `结构卖点: 折叠 / 收纳结构以供应商打样与实拍为准，待补 3 个核心卖点`,
    `合规提示: 当前为导入草稿，品牌词与绝对化用语需人工复核`,
  ];
  const specs = [
    `商品ID: ${candidate.itemid || candidate.id}`,
    `类目: ${candidate.category || '待补'}`,
    `价格: ฿${candidate.price}`,
    `数据来源: ${candidate.source || 'Priceza'}`,
    `尺寸: 待补（候选页未提供）`,
    `材质: 待补（候选页未提供）`,
    `承重: 待补（候选页未提供）`,
  ];
  return { selling: selling.join('\n'), specs: specs.join('\n') };
}

function download(filename: string, content: string, type: string) {
  const blob = new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export default function AmazonPage() {
  const [params] = useSearchParams();
  const taskId = params.get('task') || '';
  const [form, setForm] = useState<FormState>(FALLBACK);
  // 候选下拉排序：合规判定通过的排最前，其次按最近入队顺序，最后按准入分
  const candidates = useMemo(() => {
    const rows = ((window.YF_DATA?.realProducts || []) as any[]).slice();
    const priority: string[] = [];
    const decisions = STORE.getDecisions() || {};
    Object.entries(decisions).forEach(([id, decision]: [string, any]) => {
      if (decision?.status === 'approved') priority.push(id);
    });
    (STORE.getQueue() || []).forEach((entry: any) => {
      if (!priority.includes(entry.productId)) priority.push(entry.productId);
    });
    const rank = new Map(priority.map((id, index) => [id, index]));
    return rows.sort((a, b) => {
      const aRank = rank.has(a.id) ? rank.get(a.id)! : Number.MAX_SAFE_INTEGER;
      const bRank = rank.has(b.id) ? rank.get(b.id)! : Number.MAX_SAFE_INTEGER;
      return aRank - bRank;
    });
  }, []);
  const [candidateId, setCandidateId] = useState<string | undefined>(() => candidates[0]?.id);
  const [importedFrom, setImportedFrom] = useState<string>();
  const [sellingText, setSellingText] = useState(FALLBACK.selling_points.join('\n'));
  const [specsText, setSpecsText] = useState(specText(FALLBACK.specs));
  const [keywordsText, setKeywordsText] = useState(FALLBACK.keywords.join('\n'));
  const [reviewsText, setReviewsText] = useState('[]');
  const [result, setResult] = useState<any>(null);
  const [linkedRun, setLinkedRun] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [abLoading, setAbLoading] = useState(false);
  const [abResult, setAbResult] = useState<any>(null);
  const [imageResult, setImageResult] = useState<any>(null);
  const [imageLibrary, setImageLibrary] = useState<any[]>([]);
  const [imageUrl, setImageUrl] = useState('');
  const [selectedImages, setSelectedImages] = useState<string[]>([]);
  const [imageLoading, setImageLoading] = useState(false);
  const [approved, setApproved] = useState(false);
  const [view, setView] = useState<AmazonView>('package');
  const [inventoryRows, setInventoryRows] = useState<any[]>([]);
  const [runs, setRuns] = useState<any[]>([]);
  const reviewFileRef = useRef<HTMLInputElement>(null);
  const adsFileRef = useRef<HTMLInputElement>(null);
  const inventoryFileRef = useRef<HTMLInputElement>(null);
  const imageFileRef = useRef<HTMLInputElement>(null);
  const importedRef = useRef(false);

  useEffect(() => {
    if (taskId) return;
    fetch('/api/amazon/sample')
      .then((response) => (response.ok ? response.json() : null))
      .then((sample) => {
        if (!sample || importedRef.current) return;
        setForm((prev) => ({ ...prev, ...sample }));
        setSellingText(sample.selling_points.join('\n'));
        setSpecsText(specText(sample.specs));
        setKeywordsText(sample.keywords.join('\n'));
        setReviewsText(JSON.stringify(sample.reviews, null, 2));
      })
      .catch(() => message.warning('后端未启动，使用内置示例'));
  }, [taskId]);

  useEffect(() => {
    if (!taskId) return;
    let cancelled = false;
    fetch(`/api/tasks/${taskId}/package?format=json`)
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error('package'))))
      .then((pkg) => {
        if (cancelled) return;
        const brief = pkg.product_brief || {};
        const draft = pkg.listing_draft || {};
        const task = pkg.task || {};
        if (!brief.product_name && !draft.title) {
          message.warning('该任务还没有可用的 Listing 包');
          return;
        }
        importedRef.current = true;
        const category = taskAmazonCategory(brief, task);
        setForm((prev) => ({
          ...prev,
          product_name: brief.product_name || draft.title || prev.product_name,
          category: category || prev.category,
          target_price: Number(brief.target_price) || prev.target_price,
          target_user: brief.target_user || prev.target_user,
          usage_scenarios: brief.usage_scenarios?.length ? brief.usage_scenarios : prev.usage_scenarios,
        }));
        setSellingText((draft.bullet_points || []).join('\n') || brief.core_selling_point || '');
        setSpecsText(specText(brief.spec_table || {}));
        const rawKeywords = String(draft.search_terms || '').trim();
        const keywords = rawKeywords
          ? rawKeywords
              .split(/[,;\n]+/)
              .map((item) => item.trim())
              .filter(Boolean)
          : [];
        setKeywordsText((keywords.length ? keywords : [rawKeywords]).filter(Boolean).join('\n'));
        setSelectedImages([]);
        setResult(null);
        setAbResult(null);
        setImageResult(null);
        setApproved(false);
        setImportedFrom(
          `任务 ${taskId} · Listing r${draft.content_revision || 1} · 素材 ${(pkg.material_matches || []).length} 组`,
        );
        setLinkedRun(pkg.amazon_run || null);
        message.success('已载入任务的 Listing 包');
      })
      .catch(() => message.warning('任务内容包加载失败，可继续手工输入'));
    return () => {
      cancelled = true;
    };
  }, [taskId]);

  const applyCandidate = (id?: string) => {
    const candidate = candidates.find((item) => item.id === id);
    if (!candidate) {
      if (id) message.warning('未找到该候选，请重新选择');
      return;
    }
    const category = CATEGORY_MAP[String(candidate.category)] || 'Home & Kitchen > Storage & Organization';
    const priceUsd = Math.round(Number(candidate.price || 0) * THB_TO_USD * 100) / 100;
    const keywords = (candidate.keywords || []).length ? candidate.keywords : form.keywords;
    const draft = candidateDraftText(candidate);
    importedRef.current = true;
    setCandidateId(candidate.id);
    setForm((prev) => ({
      ...prev,
      product_name: candidate.title,
      brand: candidate.brand_word_hit || 'Generic',
      target_price: priceUsd || prev.target_price,
      category,
      target_user: 'Thai households and small apartments',
      usage_scenarios: [String(candidate.category || 'home storage'), 'small apartment'],
      keywords,
      gtin: '',
      manufacturer: '',
      country_of_origin: candidate.site === 'TH' ? 'Thailand' : '',
      certification: '',
    }));
    setKeywordsText(keywords.join('\n'));
    setSellingText(draft.selling);
    setSpecsText(draft.specs);
    setResult(null);
    setAbResult(null);
    setImageResult(null);
    setApproved(false);
    setImportedFrom(candidate.id);
    message.success('已载入候选：商品名 / 品牌 / 价格 / 类目 / 关键词 / 卖点 / 规格均已更新');
  };

  const importCandidate = () => {
    if (!candidateId) {
      message.warning('先选择一个选品候选');
      return;
    }
    applyCandidate(candidateId);
  };

  const makePayload = () => {    let reviews: any[] = [];
    try {
      reviews = JSON.parse(reviewsText || '[]');
      if (!Array.isArray(reviews)) throw new Error('reviews 必须是数组');
    } catch (error) {
      message.error('评论数据不是合法 JSON 数组');
      return null;
    }
    return {
      ...form,
      selling_points: parseLines(sellingText),
      specs: parseSpecs(specsText),
      keywords: parseLines(keywordsText),
      reviews,
      image_ids: selectedImages,
    };
  };

  const build = async () => {
    const payload = makePayload();
    if (!payload) return;
    setLoading(true);
    try {
      const response = await fetch('/api/amazon/build', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!response.ok) throw new Error(await response.text());
      const data = await response.json();
      setResult(data);
      setAbResult(null);
      setApproved(false);
      loadRuns();
      if (taskId && data?.run?.id) {
        const linked = { run_id: data.run.id, title: payload.product_name };
        setLinkedRun(linked);
        api
          .recordAmazonRun(taskId, linked)
          .then(() => message.success('上架包已生成并回写任务'))
          .catch(() => message.warning('上架包已生成，但回写任务失败'));
      } else {
        message.success('上架包已生成');
      }
    } catch (error: any) {
      message.error(`生成失败：${error?.message || error}`);
    } finally {
      setLoading(false);
    }
  };

  const buildAB = async () => {
    const payload = makePayload();
    if (!payload) return;
    setAbLoading(true);
    try {
      const response = await fetch('/api/amazon/build/ab', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'A/B 生成失败');
      setAbResult(data);
      setResult(data.a);
      setApproved(false);
      setView('package');
      loadRuns();
      message.success(`A/B 已生成，推荐 ${data.comparison.recommended} 版`);
    } catch (error: any) {
      message.error(`A/B 生成失败：${error?.message || error}`);
    } finally {
      setAbLoading(false);
    }
  };

  const loadImages = async () => {
    try {
      const response = await fetch('/api/amazon/images?limit=20');
      if (response.ok) setImageLibrary(await response.json());
    } catch {
      // 图片库加载失败不阻塞主流程
    }
  };

  useEffect(() => {
    loadImages();
  }, []);

  const importLocalImage = async (file?: File) => {
    if (!file) return;
    setImageLoading(true);
    try {
      const buffer = await file.arrayBuffer();
      const response = await fetch('/api/amazon/image/import', {
        method: 'POST',
        headers: {
          'Content-Type': file.type || 'application/octet-stream',
          'X-Filename': encodeURIComponent(file.name),
          'X-Source-Url': imageUrl,
        },
        body: buffer,
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || '图片导入失败');
      setImageResult(data);
      await loadImages();
      message.success(data.deduped ? '图片已存在，已载入记录' : `图片已导入：${data.check.status}`);
    } catch (error: any) {
      message.error(`图片导入失败：${error?.message || error}`);
    } finally {
      setImageLoading(false);
    }
  };

  const importUrlImage = async () => {
    if (!imageUrl.trim()) {
      message.warning('先填图片 URL');
      return;
    }
    setImageLoading(true);
    try {
      const lower = imageUrl.toLowerCase();
      const sourceSite = lower.includes('douyin')
        ? 'douyin'
        : lower.includes('taobao') || lower.includes('tmall')
          ? 'taobao'
          : lower.includes('1688')
            ? '1688'
            : lower.includes('priceza')
              ? 'priceza'
              : 'other';
      const response = await fetch('/api/amazon/image/import-url', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          url: imageUrl.trim(),
          source_site: sourceSite,
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || '图片导入失败');
      setImageResult(data);
      await loadImages();
      message.success(data.deduped ? '图片已存在，已载入记录' : `图片已导入：${data.check.status}`);
    } catch (error: any) {
      message.error(`图片导入失败：${error?.message || error}`);
    } finally {
      setImageLoading(false);
    }
  };

  const toggleImage = (record: any) => {
    setSelectedImages((prev) =>
      prev.includes(record.id) ? prev.filter((id) => id !== record.id) : [...prev, record.id],
    );
  };

  const exportJson = () => {
    if (!result) return;
    const payload = { ...result, review: { status: approved ? 'approved' : 'pending' } };
    download(`amazon_${result.input.product_name}_package.json`, JSON.stringify(payload, null, 2), 'application/json');
  };

  const exportMarkdown = () => {
    if (!result) return;
    const review = `\n## 7. 人工审核\n\n结论：**${approved ? '通过' : '待审核'}**\n`;
    download(`amazon_${result.input.product_name}_package.md`, `${result.markdown}${review}`, 'text/markdown');
  };

  const downloadRunFile = async (path: string, label: string) => {
    const runId = result?.run?.id;
    if (!runId) {
      message.warning('先生成上架包');
      return;
    }
    try {
      const filename = await downloadUrl(`/api/amazon/runs/${runId}/${path}`);
      message.success(`${label}已保存：${filename}`);
    } catch (error) {
      // 不跳新标签页，失败就在原地提示
      message.error(errorText(error, `${label}下载失败`));
    }
  };

  const exportZip = () => downloadRunFile('package.zip', '上架包 ZIP');

  const loadRuns = async () => {
    try {
      const response = await fetch('/api/amazon/runs?limit=10');
      if (response.ok) setRuns(await response.json());
    } catch {
      // 历史记录加载失败不阻塞主流程
    }
  };

  useEffect(() => {
    loadRuns();
  }, []);

  const openRun = async (runId: string) => {
    try {
      const response = await fetch(`/api/amazon/runs/${runId}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || '加载失败');
      setResult({ ...data.package, run: data.run });
      setApproved(data.run.status === 'approved');
      setView('package');
      message.success(`已加载 ${data.run.product_name}`);
    } catch (error: any) {
      message.error(`加载失败：${error?.message || error}`);
    }
  };

  const reviewRun = async (decision: 'approved' | 'rejected') => {
    if (!result?.run?.id) {
      setApproved(decision === 'approved');
      return;
    }
    try {
      const response = await fetch(`/api/amazon/runs/${result.run.id}/review`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ decision, operator: '苗', note: '' }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || '审核失败');
      setResult((prev: any) => ({ ...prev, run: data.run }));
      setApproved(decision === 'approved');
      loadRuns();
      message.success(decision === 'approved' ? '已记录审核通过' : '已记录驳回');
    } catch (error: any) {
      message.error(`审核失败：${error?.message || error}`);
    }
  };

  const importCsv = async (kind: 'reviews' | 'ads' | 'inventory', file?: File) => {
    if (!file) return;
    try {
      const text = await file.text();
      const response = await fetch(`/api/amazon/import/${kind}`, {
        method: 'POST',
        headers: { 'Content-Type': 'text/csv; charset=utf-8' },
        body: text,
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || '导入失败');
      if (kind === 'reviews') {
        setReviewsText(JSON.stringify(data.rows, null, 2));
        message.success(`已导入 ${data.count} 条评论`);
      } else if (kind === 'inventory') {
        setInventoryRows(data.rows);
        message.success(`已导入 ${data.count} 个 SKU 的库存`);
      } else {
        setForm((prev) => ({ ...prev, ads: data.ads }));
        message.success(`已导入广告数据（${data.rows} 行，自动汇总）`);
      }
      if (data.warnings?.length) message.warning(data.warnings.join('；'));
    } catch (error: any) {
      message.error(`导入失败：${error?.message || error}`);
    }
  };

  const listingTab = result ? (
    <div>
      <div className="amz-block">
        <div className="amz-label">标题（{result.listing.title_length} 字符）</div>
        <div className="amz-title">{result.listing.title}</div>
      </div>
      <div className="amz-block">
        <div className="amz-label">五点</div>
        <ol className="amz-bullets">
          {result.listing.bullets.map((bullet: string, index: number) => (
            <li key={index}>{bullet}</li>
          ))}
        </ol>
      </div>
      <div className="amz-block">
        <div className="amz-label">描述</div>
        <p>{result.listing.description}</p>
      </div>
      <div className="amz-block">
        <div className="amz-label">Search Terms（{result.listing.search_terms_bytes} 字节）</div>
        <div className="ops-mono">{result.listing.search_terms || '—'}</div>
      </div>
      <div className="amz-block">
        <div className="amz-label">A+ 大纲</div>
        <ul>
          {result.listing.a_plus_outline.map((item: string) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </div>
    </div>
  ) : (
    <Text type="secondary">点击「生成上架包」后在这里查看 Listing。</Text>
  );

  const complianceTab = result ? (
    <div>
      <Space align="center" style={{ marginBottom: 12 }}>
        <Tag color={result.compliance.status === 'PASS' ? 'green' : result.compliance.status === 'FAIL' ? 'red' : 'gold'}>
          {result.compliance.status}
        </Tag>
        <Text type="secondary">
          ERROR {result.compliance.error_count} · WARNING {result.compliance.warning_count}
        </Text>
      </Space>
      {result.compliance.issues.length ? (
        result.compliance.issues.map((issue: any, index: number) => (
          <Alert
            key={index}
            style={{ marginBottom: 8 }}
            type={issue.level === 'ERROR' ? 'error' : 'warning'}
            showIcon
            message={issue.message}
            description={`${issue.code} · ${issue.field}`}
          />
        ))
      ) : (
        <Alert type="success" showIcon message="没有命中禁词、字符或规格一致性问题" />
      )}
    </div>
  ) : null;

  const keywordTab = result ? (
    <div>
      <Statistic title="关键词覆盖率" value={result.keyword_coverage.coverage * 100} suffix="%" precision={0} />
      <div style={{ marginTop: 12 }}>
        <div className="amz-label">未覆盖</div>
        {result.keyword_coverage.missing.length ? (
          <Space wrap>
            {result.keyword_coverage.missing.map((keyword: string) => (
              <Tag color="gold" key={keyword}>{keyword}</Tag>
            ))}
          </Space>
        ) : (
          <Text type="secondary">全部覆盖</Text>
        )}
      </div>
    </div>
  ) : null;

  const reviewTab = result ? (
    result.reviews.status === 'ok' ? (
      <div>
        <Space size="large" style={{ marginBottom: 12 }}>
          <Statistic title="评论样本" value={result.reviews.total} />
          <Statistic title="差评率" value={result.reviews.negative_rate * 100} suffix="%" precision={0} />
        </Space>
        {result.reviews.pain_points.map((point: any) => (
          <div className="amz-bar" key={point.label}>
            <span>{point.label}</span>
            <div className="amz-bar-track">
              <div style={{ width: `${Math.round(point.share * 100)}%` }} />
            </div>
            <span className="ops-mono">{point.count}</span>
          </div>
        ))}
        <ul>
          {result.reviews.actions.map((action: string) => (
            <li key={action}>{action}</li>
          ))}
        </ul>
      </div>
    ) : (
      <Text type="secondary">没有评论样本；在左侧贴入评论 JSON 后重新生成。</Text>
    )
  ) : null;

  const adsTab = result ? (
    result.ads.status === 'ok' ? (
      <div>
        <div className="amz-stat-grid">
          <Statistic title="CTR" value={result.ads.ctr * 100} suffix="%" precision={2} />
          <Statistic title="CVR" value={result.ads.cvr * 100} suffix="%" precision={2} />
          <Statistic title="ACOS" value={result.ads.acos * 100} suffix="%" precision={1} />
          <Statistic title="ROAS" value={result.ads.roas} precision={1} />
          <Statistic title="CPA" value={result.ads.cpa} prefix="$" precision={2} />
        </div>
        <ul style={{ marginTop: 12 }}>
          {result.ads.actions.map((action: string) => (
            <li key={action}>{action}</li>
          ))}
        </ul>
      </div>
    ) : (
      <Text type="secondary">缺少广告数据；填 impressions / clicks / orders / spend / sales 后重新生成。</Text>
    )
  ) : null;

  const evalTab = result ? (
    <div className="amz-stat-grid">
      <Statistic title="关键词覆盖" value={result.eval.keyword_coverage * 100} suffix="%" precision={0} />
      <Statistic title="Listing 结构" value={result.eval.listing_structure_pass ? '通过' : '不通过'} />
      <Statistic title="合规" value={result.eval.compliance_pass ? '通过' : '不通过'} />
      <Statistic title="知识引用" value={result.eval.knowledge_hits || 0} />
      <Statistic title="Token 用量" value={result.eval.token_cost || 0} />
    </div>
  ) : null;

  const knowledgeTab = result ? (    <div>
      <div className="amz-label">检索 query</div>
      <div className="ops-mono" style={{ marginBottom: 12 }}>
        {result.knowledge?.query || '—'}
      </div>
      {result.knowledge?.hits?.length ? (
        result.knowledge.hits.map((hit: any) => (
          <div className="kb-hit" key={hit.id}>
            <div className="kb-hit-head">
              <strong>{hit.title}</strong>
              <Tag>{hit.category}</Tag>
              <span className="ops-mono">score {hit.score}</span>
            </div>
            <div className="hint">
              {hit.source} · {hit.source_type}
            </div>
            <p>{hit.text}</p>
          </div>
        ))
      ) : (
        <Text type="secondary">没有命中知识库，检查 query 或知识库文件。</Text>
      )}
    </div>
  ) : null;

  const abTab = abResult ? (
    <div>
      <Alert
        type="success"
        showIcon
        style={{ marginBottom: 12 }}
        message={`推荐 ${abResult.comparison.recommended} 版`}
        description={abResult.comparison.reason}
      />
      <Table
        size="small"
        rowKey="metric"
        pagination={false}
        dataSource={abResult.comparison.rows}
        columns={[
          { title: '指标', dataIndex: 'metric', width: 140 },
          { title: 'A 版', dataIndex: 'a' },
          { title: 'B 版', dataIndex: 'b' },
        ]}
      />
      <Space style={{ marginTop: 12 }}>
        <Button onClick={() => { setResult(abResult.a); setApproved(false); }}>查看 A 版</Button>
        <Button onClick={() => { setResult(abResult.b); setApproved(false); }}>查看 B 版</Button>
      </Space>
    </div>
  ) : (
    <Text type="secondary">先点右上角「生成 A/B」，会同时生成两版 Listing 并比较合规、覆盖率和 Token。</Text>
  );

  const imageTab = (
    <div>
      <Space wrap style={{ marginBottom: 8 }}>
        <Input
          size="small"
          value={imageUrl}
          onChange={(event) => setImageUrl(event.target.value)}
          placeholder="淘宝/抖音/Priceza 图片 URL"
          style={{ width: 340 }}
        />
        <Button size="small" type="primary" loading={imageLoading} onClick={importUrlImage}>
          URL 导入
        </Button>
        <Button size="small" icon={<UploadOutlined />} onClick={() => imageFileRef.current?.click()}>
          本地图片
        </Button>
      </Space>
      <Text type="secondary" style={{ display: 'block', marginBottom: 10 }}>
        上传或粘贴图片地址即可；来源只做展示，不做授权拦截。
      </Text>
      <input
        ref={imageFileRef}
        id="image-check"
        type="file"
        accept="image/*"
        style={{ display: 'none' }}
        onChange={(event) => {
          importLocalImage(event.target.files?.[0]);
          event.target.value = '';
        }}
      />
      {imageResult ? (
        (() => {
          const record = imageResult.image;
          const check = imageResult.check;
          return (
            <div className="img-current">
              <img src={record.file_url} className="img-check-preview" alt="主图预览" />
              <div className="img-current-body">
                <Space wrap style={{ marginBottom: 8 }}>
                  <Tag color={check.status === 'PASS' ? 'green' : check.status === 'FAIL' ? 'red' : 'gold'}>
                    {check.status}
                  </Tag>
                  <Text type="secondary">
                    {IMAGE_SOURCE_LABEL[record.source_site] || record.source_site} · {record.sha256.slice(0, 12)}
                  </Text>
                </Space>
                <div className="img-metrics">
                  <div><small>尺寸</small><strong>{check.metrics.width}×{check.metrics.height}</strong></div>
                  <div><small>白底</small><strong>{Math.round(check.metrics.white_ratio * 100)}%</strong></div>
                  <div><small>主体占比</small><strong>{Math.round(check.metrics.subject_ratio * 100)}%</strong></div>
                  <div><small>文件</small><strong>{check.metrics.file_kb} KB</strong></div>
                </div>
                <Space wrap style={{ marginBottom: 8 }}>
                  <Checkbox
                    checked={selectedImages.includes(record.id)}
                    onChange={() => toggleImage(record)}
                  >
                    加入上架包
                  </Checkbox>
                </Space>
                {check.checks.map((item: any) => (
                  <div className="img-check-row" key={item.id}>
                    <Tag color={item.level === 'PASS' ? 'green' : item.level === 'FAIL' ? 'red' : 'gold'}>
                      {item.level}
                    </Tag>
                    <span>{item.label}</span>
                    <span className="hint">{item.message}</span>
                  </div>
                ))}
                <Alert
                  style={{ marginTop: 10 }}
                  type="warning"
                  showIcon
                  message="文字 / Logo / 水印需要人工确认"
                  description="当前只做尺寸、白底、主体占比和格式检查；视觉检测需要接视觉模型。"
                />
              </div>
            </div>
          );
        })()
      ) : (
        <Text type="secondary">还没有导入图片；上传本地图或粘贴 URL 后显示检查结果。</Text>
      )}

      <Divider orientation="left" plain>图片库（{imageLibrary.length}）</Divider>
      {imageLibrary.length ? (
        <div className="img-library">
          {imageLibrary.map((record: any) => (
            <div
              className={`img-lib-card ${selectedImages.includes(record.id) ? 'is-selected' : ''}`}
              key={record.id}
            >
              <img src={record.file_url} alt={record.filename} />
              <div className="img-lib-body">
                <Space wrap>
                  <Tag>{IMAGE_SOURCE_LABEL[record.source_site] || record.source_site}</Tag>
                  <Tag>{record.check_status}</Tag>
                </Space>
                <div className="hint">{record.filename}</div>
                <Space wrap>
                  <Checkbox
                    checked={selectedImages.includes(record.id)}
                    onChange={() => toggleImage(record)}
                  >
                    加入
                  </Checkbox>
                </Space>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <Text type="secondary">图片库为空；导入后会记录来源、授权和哈希。</Text>
      )}
    </div>
  );

  return (
    <div>
      <PageHead
        eyebrow="AMAZON LISTING OPS"
        title="Amazon 单品上架包"
        sub="输入商品/关键词/评论/广告数据，一次生成 Listing、合规结论、差评归因、广告动作和评测指标。"
        actions={
          <>
            {taskId ? (
              <Link className="btn" to={`/tasks/${taskId}`}>
                返回任务详情
              </Link>
            ) : null}
            <Button icon={<ReloadOutlined />} onClick={() => setResult(null)}>清空结果</Button>
            <Button
              icon={<ExperimentOutlined />}
              loading={abLoading}
              onClick={buildAB}
            >
              生成 A/B
            </Button>
            <Button
              type="primary"
              icon={<ThunderboltOutlined />}
              loading={loading}
              onClick={build}
            >
              生成上架包
            </Button>
          </>
        }
      />

      {taskId ? (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message={`任务 ${taskId} · 已按任务 Listing 包预填`}
          description={
            linkedRun
              ? `商品名 / 目标价 / 卖点 / Search Terms 来自任务；最近上架包 ${linkedRun.run_id} 已回写任务。`
              : '商品名 / 目标价 / 卖点 / Search Terms 来自任务；生成上架包时会重新做合规校验，图片需另行补充。'
          }
          action={
            <Link className="btn" to={`/materials?task=${taskId}`}>
              打开素材库
            </Link>
          }
        />
      ) : null}

      <Segmented
        className="amz-view-switch"
        value={view}
        onChange={(value) => setView(value as AmazonView)}
        options={[
          { label: '① 上架包', value: 'package' },
          { label: `② 库存补货${inventoryRows.length ? ` (${inventoryRows.length})` : ''}`, value: 'inventory' },
          { label: `③ 审核历史${runs.length ? ` (${runs.length})` : ''}`, value: 'history' },
        ]}
      />

      {abResult && view === 'package' ? (
        <Alert
          type="success"
          showIcon
          style={{ marginBottom: 12 }}
          message={`A/B 已生成，推荐 ${abResult.comparison.recommended} 版`}
          description={abResult.comparison.reason}
          action={
            <Space>
              <Button size="small" onClick={() => { setResult(abResult.a); setApproved(false); }}>看 A</Button>
              <Button size="small" onClick={() => { setResult(abResult.b); setApproved(false); }}>看 B</Button>
            </Space>
          }
        />
      ) : null}

      {view === 'package' ? (
      <div className="amz-layout">
        <Card title="输入（可替换为 SP-API / 领星 / 积加导出）" size="small">
          <div className="amz-field">
            <label>从选品资料包导入（草稿）</label>
            <Space.Compact style={{ width: '100%' }}>
              <Select
                showSearch
                allowClear
                value={candidateId}
                onChange={(value) => {
                  if (!value) {
                    setCandidateId(undefined);
                    setImportedFrom(undefined);
                    return;
                  }
                  applyCandidate(value);
                }}
                placeholder="选择候选，自动带出商品名/价格/类目/卖点/规格"
                style={{ flex: 1 }}
                options={candidates.map((candidate) => ({
                  value: candidate.id,
                  label: `${String(candidate.title).slice(0, 48)} · ฿${candidate.price}`,
                }))}
                filterOption={(input, option) =>
                  String(option?.label || '').toLowerCase().includes(input.toLowerCase())
                }
              />
              <Button onClick={importCandidate}>载入</Button>
            </Space.Compact>
            <div className="hint">自动填商品名/品牌/价格/类目/关键词，并生成卖点与规格草稿</div>
          </div>
          {importedFrom ? (
            <Alert
              type="warning"
              showIcon
              style={{ marginBottom: 10 }}
              message={`已从 ${importedFrom} 载入资料`}
              description={
                taskId
                  ? '商品名 / 目标价 / 卖点 / Search Terms 来自任务 Listing 包；规格来自产品方案，图片与评论仍需补充。'
                  : '商品名/价格/类目/关键词来自候选；卖点与规格已按候选数据生成草稿，尺寸、材质与承重仍需供应商补充。'
              }
            />
          ) : null}
          <div className="amz-field">
            <label>商品名</label>
            <Input value={form.product_name} onChange={(event) => setForm({ ...form, product_name: event.target.value })} />
          </div>
          <div className="amz-row">
            <div className="amz-field">
              <label>品牌</label>
              <Input value={form.brand} onChange={(event) => setForm({ ...form, brand: event.target.value })} />
            </div>
            <div className="amz-field">
              <label>目标价（USD）</label>
              <InputNumber
                style={{ width: '100%' }}
                min={0.01}
                value={form.target_price}
                onChange={(value) => setForm({ ...form, target_price: Number(value) || 0 })}
              />
            </div>
          </div>
          <div className="amz-field">
            <label>类目</label>
            <AutoComplete
              value={form.category}
              options={AMAZON_CATEGORIES.map((value) => ({ value }))}
              onChange={(value) => setForm({ ...form, category: value })}
              filterOption={(input, option) =>
                String(option?.value || '').toLowerCase().includes(input.toLowerCase())
              }
              style={{ width: '100%' }}
            />
          </div>
          <div className="amz-field">
            <label>目标人群</label>
            <Input value={form.target_user} onChange={(event) => setForm({ ...form, target_user: event.target.value })} />
          </div>
          <div className="amz-row">
            <div className="amz-field">
              <label>GTIN / UPC / EAN</label>
              <Input
                value={form.gtin}
                placeholder="12/13 位条码，留空表示申请豁免"
                onChange={(event) => setForm({ ...form, gtin: event.target.value })}
              />
            </div>
            <div className="amz-field">
              <label>制造商</label>
              <Input value={form.manufacturer} onChange={(event) => setForm({ ...form, manufacturer: event.target.value })} />
            </div>
          </div>
          <div className="amz-row">
            <div className="amz-field">
              <label>原产国</label>
              <Input
                value={form.country_of_origin}
                placeholder="如 China / Thailand"
                onChange={(event) => setForm({ ...form, country_of_origin: event.target.value })}
              />
            </div>
            <div className="amz-field">
              <label>认证（逗号分隔）</label>
              <Input
                value={form.certification}
                placeholder="如 CE, FCC, GPSR"
                onChange={(event) => setForm({ ...form, certification: event.target.value })}
              />
            </div>
          </div>
          <div className="amz-field">
            <label>卖点（一行一条，建议 5 条；用 `标签: 说明` 格式）</label>
            <Input.TextArea rows={6} value={sellingText} onChange={(event) => setSellingText(event.target.value)} />
          </div>
          <div className="amz-field">
            <label>规格（一行一条，`键: 值`）</label>
            <Input.TextArea rows={5} value={specsText} onChange={(event) => setSpecsText(event.target.value)} />
          </div>
          <div className="amz-field">
            <label>关键词（一行一个）</label>
            <Input.TextArea rows={5} value={keywordsText} onChange={(event) => setKeywordsText(event.target.value)} />
          </div>
          <div className="amz-field">
            <label>评论 JSON（rating/title/body 数组）</label>
            <div className="amz-import-row">
              <Button size="small" icon={<UploadOutlined />} onClick={() => reviewFileRef.current?.click()}>
                导入评论 CSV
              </Button>
              <Button size="small" type="link" onClick={() => download('reviews_template.csv', REVIEW_TEMPLATE, 'text/csv')}>
                下载模板
              </Button>
            </div>
            <Input.TextArea rows={5} value={reviewsText} onChange={(event) => setReviewsText(event.target.value)} />
          </div>
          <div className="amz-label">广告数据</div>
          <div className="amz-import-row">
            <Button size="small" icon={<UploadOutlined />} onClick={() => adsFileRef.current?.click()}>
              导入广告 CSV
            </Button>
            <Button size="small" type="link" onClick={() => download('ads_template.csv', ADS_TEMPLATE, 'text/csv')}>
              下载模板
            </Button>
          </div>
          <div className="amz-row">
            {(['impressions', 'clicks', 'orders', 'spend', 'sales'] as const).map((key) => (
              <div className="amz-field" key={key}>
                <label>{key}</label>
                <InputNumber
                  style={{ width: '100%' }}
                  min={0}
                  value={form.ads[key] || 0}
                  onChange={(value) => setForm({ ...form, ads: { ...form.ads, [key]: Number(value) || 0 } })}
                />
              </div>
            ))}
          </div>
          <input
            ref={reviewFileRef}
            id="review-csv"
            type="file"
            accept=".csv,text/csv"
            style={{ display: 'none' }}
            onChange={(event) => {
              importCsv('reviews', event.target.files?.[0]);
              event.target.value = '';
            }}
          />
          <input
            ref={adsFileRef}
            id="ads-csv"
            type="file"
            accept=".csv,text/csv"
            style={{ display: 'none' }}
            onChange={(event) => {
              importCsv('ads', event.target.files?.[0]);
              event.target.value = '';
            }}
          />
        </Card>

        <Card
          title="输出"
          size="small"
          extra={
            result ? (
              <Space>
                <Tag color={result.compliance.status === 'PASS' ? 'green' : 'gold'}>
                  合规 {result.compliance.status}
                </Tag>
                {result.generation?.mode === 'llm' ? (
                  <Tag color="blue">{result.generation.variant} 版</Tag>
                ) : null}
                <Button size="small" type="primary" icon={<DownloadOutlined />} onClick={exportZip}>上架包 ZIP</Button>
                <Button size="small" onClick={() => downloadRunFile('flat-file?format=csv', 'Amazon Flat File')}>Flat File</Button>
                <Button size="small" onClick={() => downloadRunFile('shopee-template.xlsx', 'Shopee 模板')}>Shopee 模板</Button>
                <Button size="small" icon={<DownloadOutlined />} onClick={exportJson}>JSON</Button>
                <Button size="small" icon={<DownloadOutlined />} onClick={exportMarkdown}>MD</Button>
                <Button
                  size="small"
                  type={approved ? 'primary' : 'default'}
                  icon={<CheckCircleOutlined />}
                  onClick={() => reviewRun('approved')}
                >
                  {approved ? '已审核通过' : '人工审核通过'}
                </Button>
              </Space>
            ) : null
          }
        >
          {result ? (
            <>
              {result.export?.zip_name ? (
                <Alert
                  type="success"
                  showIcon
                  style={{ marginBottom: 12 }}
                  message={`上架包文件已生成：${result.export.zip_name}`}
                  description={`服务器路径：${result.export.zip_path || '—'} · 含 Amazon Flat File、Shopee 模板、图片检查、Listing / 合规 / 关键词 / 评论 / 广告 / 评测`}
                  action={<Button size="small" onClick={exportZip}>下载 ZIP</Button>}
                />
              ) : null}
              <Tabs
                items={[
                  { key: 'listing', label: 'Listing', children: listingTab },
                  { key: 'compliance', label: '合规', children: complianceTab },
                  { key: 'knowledge', label: '知识库', children: knowledgeTab },
                  { key: 'image', label: '图片合规', children: imageTab },
                  { key: 'keywords', label: '关键词', children: keywordTab },
                  { key: 'reviews', label: '评论', children: reviewTab },
                  { key: 'ads', label: '广告', children: adsTab },
                  { key: 'eval', label: '评测', children: evalTab },
                  { key: 'ab', label: 'A/B 对比', children: abTab },
                ]}
              />
            </>
          ) : (
            <div className="amz-empty">
              <AmazonOutlined />
              <strong>还没有生成上架包</strong>
              <span>左侧是示例输入；点右上角「生成上架包」跑一遍完整链路。</span>
            </div>
          )}
        </Card>
      </div>
      ) : null}

      {view === 'inventory' ? (
      <Card
        title="库存补货（CSV 导入）"
        size="small"
        className="amz-card-inventory"
        style={{ marginTop: 16 }}
        extra={
          <Space>
            <Button size="small" icon={<UploadOutlined />} onClick={() => inventoryFileRef.current?.click()}>
              导入库存 CSV
            </Button>
            <Button size="small" type="link" onClick={() => download('inventory_template.csv', INVENTORY_TEMPLATE, 'text/csv')}>
              下载模板
            </Button>
          </Space>
        }
      >
        {inventoryRows.length ? (
          <Table
            size="small"
            rowKey="sku"
            pagination={false}
            scroll={{ x: 980 }}
            dataSource={inventoryRows}
            columns={[
              { title: 'SKU', dataIndex: 'sku', width: 120 },
              { title: '可售', dataIndex: 'on_hand', width: 70 },
              { title: '在途', dataIndex: 'inbound', width: 70 },
              { title: '30天销量', dataIndex: 'units_sold_30d', width: 90 },
              { title: '日均', dataIndex: 'daily_sales', width: 70 },
              {
                title: '覆盖天数',
                dataIndex: 'cover_days',
                width: 90,
                render: (value: number | null) => (value == null ? '—' : value),
              },
              { title: '补货点', dataIndex: 'reorder_point', width: 80 },
              {
                title: '建议补货',
                dataIndex: 'suggested_qty',
                width: 90,
                render: (value: number) => <strong>{value}</strong>,
              },
              {
                title: '状态',
                dataIndex: 'status',
                width: 100,
                render: (value: string) => (
                  <Tag color={value === '断货风险' ? 'red' : value === '库存偏高' ? 'gold' : value === '健康' ? 'green' : 'default'}>
                    {value}
                  </Tag>
                ),
              },
              { title: '预计断货', dataIndex: 'stockout_date', width: 110 },
            ]}
          />
        ) : (
          <Text type="secondary">导入库存 CSV 后，这里会算出覆盖天数、补货点和建议补货量。</Text>
        )}
        <input
          ref={inventoryFileRef}
          id="inventory-csv"
          type="file"
          accept=".csv,text/csv"
          style={{ display: 'none' }}
          onChange={(event) => {
            importCsv('inventory', event.target.files?.[0]);
            event.target.value = '';
          }}
        />
      </Card>
      ) : null}

      {view === 'history' ? (
      <Card
        title="最近生成与审核"
        size="small"
        className="amz-card-history"
        style={{ marginTop: 16 }}
        extra={<Button size="small" onClick={loadRuns}>刷新</Button>}
      >
        {runs.length ? (
          <Table
            size="small"
            rowKey="id"
            pagination={false}
            dataSource={runs}
            columns={[
              { title: '商品', dataIndex: 'product_name', width: 220 },
              {
                title: '合规',
                dataIndex: 'compliance_status',
                width: 80,
                render: (value: string) => <Tag color={value === 'PASS' ? 'green' : 'gold'}>{value || '—'}</Tag>,
              },
              {
                title: '关键词覆盖',
                dataIndex: 'keyword_coverage',
                width: 100,
                render: (value: number) => `${Math.round((value || 0) * 100)}%`,
              },
              {
                title: '状态',
                dataIndex: 'status',
                width: 90,
                render: (value: string) => (
                  <Tag color={value === 'approved' ? 'green' : value === 'rejected' ? 'red' : 'gold'}>
                    {value === 'approved' ? '已通过' : value === 'rejected' ? '已驳回' : '待审核'}
                  </Tag>
                ),
              },
              { title: '审核人', dataIndex: 'operator', width: 80, render: (value: string) => value || '—' },
              {
                title: '创建时间',
                dataIndex: 'created_at',
                width: 170,
                render: (value: string) =>
                  value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '—',
              },
              {
                title: '操作',
                width: 70,
                render: (_: unknown, record: any) => (
                  <Button size="small" type="link" onClick={() => openRun(record.id)}>查看</Button>
                ),
              },
            ]}
          />
        ) : (
          <Text type="secondary">还没有记录；生成一次上架包就会落库。</Text>
        )}
      </Card>
      ) : null}
    </div>
  );
}
