import {
  FileTextOutlined,
  ReloadOutlined,
  ScanOutlined,
} from '@ant-design/icons';
import {
  Alert,
  App,
  Button,
  Card,
  Col,
  Empty,
  Input,
  Row,
  Segmented,
  Select,
  Space,
  Table,
  Tabs,
  Tag,
  Typography,
} from 'antd';
import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { useProduct } from '../product-context';
import { PageHead, StatGrid, StatusTag } from './ui';
import './ops.css';
import { errorText } from '../error-text';

const DATA = window.YF_DATA;
const API = window.YF_API;

const EVIDENCE_LABEL: Record<string, string> = {
  OWN_FACT: '自有事实',
  COMPETITOR_FACT: '竞品事实',
  CUSTOMER_FEEDBACK: '客户反馈',
  PLATFORM_RULE: '平台规则',
  MARKET_DATA: '市场数据',
  INFERENCE: '模型推断',
};

function stripForbidden(text: string) {
  return text
    .replace(/\bbest\b/gi, '')
    .replace(/100\s*%/gi, '')
    .replace(/(^|[^a-z-])free([^a-z-]|$)/gi, '$1$2')
    .replace(/\bwaterproof\b/gi, '')
    .replace(/\bcure\b/gi, '')
    .replace(/\bfda\b/gi, '')
    .replace(/\s{2,}/g, ' ')
    .trim();
}

function MockContentPage() {
  const { message } = App.useApp();
  const [params] = useSearchParams();
  const [productId, setProductId] = useState(params.get('product') || 'p1');
  const [tab, setTab] = useState('keywords');
  const [content, setContent] = useState<any>(null);
  const [draft, setDraft] = useState<any>(null);
  const [lint, setLint] = useState<any[]>([]);
  const [claimFilter, setClaimFilter] = useState('ALL');
  const [linting, setLinting] = useState(false);
  const [regenerating, setRegenerating] = useState(false);

  const product = useMemo(
    () => DATA.products.find((item: any) => item.id === productId) || DATA.products[0],
    [productId],
  );

  const load = async (nextProductId: string) => {
    const source = DATA.content[nextProductId] || DATA.content.p1;
    const cloned = JSON.parse(JSON.stringify(source));
    setContent(cloned);
    setDraft(cloned.draft);
    setLint(await API.lintListing(cloned.draft, cloned.claims, product?.keywords?.[0]));
  };

  useEffect(() => {
    load(productId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [productId]);

  if (!content || !draft) {
    return <Card loading />;
  }

  const keywords = content.keywords;
  const allKeywords = keywords.primary.concat(keywords.secondary, keywords.longTail);
  const unverified = content.claims.filter((claim: any) => claim.status === 'UNVERIFIED').length;
  const issueCount = lint.filter((item: any) => item.level !== 'PASS').length;

  const runLint = async () => {
    setLinting(true);
    const next = await API.lintListing(draft, content.claims, product?.keywords?.[0]);
    setLint(next);
    setLinting(false);
    const errors = next.filter((item: any) => item.level === 'ERROR').length;
    const warnings = next.filter((item: any) => item.level === 'WARNING').length;
    message.success(errors ? `校验完成：${errors} 个 ERROR` : warnings ? `校验完成：${warnings} 个警告` : '校验通过');
  };

  const fix = async () => {
    const nextDraft = {
      ...draft,
      title: stripForbidden(draft.title),
      description: stripForbidden(draft.description),
      searchTerms: stripForbidden(draft.searchTerms),
      bullets: draft.bullets.map((bullet: any) => ({ ...bullet, text: stripForbidden(bullet.text) })),
    };
    setDraft(nextDraft);
    setLint(await API.lintListing(nextDraft, content.claims, product?.keywords?.[0]));
    message.success('已移除禁用词并重新校验');
  };

  const regenerate = async () => {
    setRegenerating(true);
    await new Promise((resolve) => setTimeout(resolve, 650));
    const source = DATA.content[productId] || DATA.content.p1;
    const nextContent = { ...content, revision: content.revision + 1 };
    const nextDraft = JSON.parse(JSON.stringify(source.draft));
    setContent(nextContent);
    setDraft(nextDraft);
    setLint(await API.lintListing(nextDraft, content.claims, product?.keywords?.[0]));
    setRegenerating(false);
    message.success(`已重新生成 r${nextContent.revision} 草稿，旧素材匹配需重跑`);
  };

  const keywordCard = (title: string, list: any[]) => (
    <Card size="small" title={title} extra={<Tag>{list.length} 个</Tag>}>
      {list.map((item: any) => (
        <div key={item.term} style={{ display: 'flex', justifyContent: 'space-between', gap: 8, padding: '7px 0', borderBottom: '1px dashed #eee9de' }}>
          <div>
            <div style={{ fontSize: 12, fontWeight: 500 }}>{item.term}</div>
            <div className="ops-mono">月搜索 {Number(item.volume).toLocaleString()}</div>
          </div>
          <Tag color={item.competition === '高' ? 'red' : item.competition === '中' ? 'gold' : 'green'}>{item.competition}竞争</Tag>
        </div>
      ))}
    </Card>
  );

  const listingTab = (
    <Row gutter={14}>
      <Col xs={24} lg={15}>
        <Card size="small" title="Listing 草稿">
          <div style={{ marginBottom: 12 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
              <strong>标题</strong>
              <span className="ops-mono">{draft.title.length} / 200</span>
            </div>
            <Input.TextArea
              rows={2}
              value={draft.title}
              onChange={(event) => setDraft({ ...draft, title: event.target.value })}
            />
          </div>
          <div style={{ marginBottom: 12 }}>
            <strong>五点描述</strong>
            {draft.bullets.map((bullet: any, index: number) => (
              <div key={index} style={{ marginTop: 8 }}>
                <div className="ops-mono" style={{ marginBottom: 3 }}>0{index + 1} · {bullet.evidenceId}</div>
                <Input.TextArea
                  rows={2}
                  value={bullet.text}
                  onChange={(event) => {
                    const bullets = draft.bullets.slice();
                    bullets[index] = { ...bullet, text: event.target.value };
                    setDraft({ ...draft, bullets });
                  }}
                />
              </div>
            ))}
          </div>
          <div style={{ marginBottom: 12 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
              <strong>描述</strong>
            </div>
            <Input.TextArea
              rows={4}
              value={draft.description}
              onChange={(event) => setDraft({ ...draft, description: event.target.value })}
            />
          </div>
          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
              <strong>Search Terms</strong>
              <span className="ops-mono">
                {typeof TextEncoder !== 'undefined' ? new TextEncoder().encode(draft.searchTerms).length : draft.searchTerms.length} / 250 bytes
              </span>
            </div>
            <Input.TextArea
              rows={2}
              value={draft.searchTerms}
              onChange={(event) => setDraft({ ...draft, searchTerms: event.target.value })}
            />
          </div>
        </Card>
      </Col>
      <Col xs={24} lg={9}>
        <Card
          size="small"
          title="Lint 结果"
          extra={<Tag color={lint.some((item: any) => item.level === 'ERROR') ? 'red' : lint.some((item: any) => item.level === 'WARNING') ? 'gold' : 'green'}>
            {lint.filter((item: any) => item.level !== 'PASS').length} 个问题
          </Tag>}
          style={{ marginBottom: 12 }}
        >
          {lint.map((item: any) => (
            <Alert
              key={`${item.code}-${item.message}`}
              style={{ marginBottom: 6 }}
              type={item.level === 'ERROR' ? 'error' : item.level === 'WARNING' ? 'warning' : 'success'}
              showIcon
              message={item.code}
              description={item.message}
            />
          ))}
          <Space style={{ marginTop: 8 }}>
            <Button size="small" onClick={fix}>修复禁用词</Button>
          </Space>
        </Card>
        <Card size="small" title={`Claims 摘要（${unverified} 未证实）`}>
          {content.claims.map((claim: any) => (
            <div key={claim.id} style={{ padding: '6px 0', borderBottom: '1px dashed #eee9de', fontSize: 11.5 }}>
              <Tag color={claim.status === 'VERIFIED' ? 'green' : 'gold'}>{claim.status}</Tag>
              {claim.text}
            </div>
          ))}
          <div style={{ marginTop: 8, fontSize: 11, color: '#8a948e' }}>
            未证实声明在 G4 会被拦截，不能进入最终内容包。
          </div>
        </Card>
      </Col>
    </Row>
  );

  const claimsTab = (
    <div>
      <Segmented
        style={{ marginBottom: 12 }}
        value={claimFilter}
        onChange={(value) => setClaimFilter(String(value))}
        options={[
          { label: `全部 ${content.claims.length}`, value: 'ALL' },
          { label: `已证实 ${content.claims.filter((c: any) => c.status === 'VERIFIED').length}`, value: 'VERIFIED' },
          { label: `未证实 ${content.claims.filter((c: any) => c.status === 'UNVERIFIED').length}`, value: 'UNVERIFIED' },
        ]}
      />
      {content.claims
        .filter((claim: any) => claimFilter === 'ALL' || claim.status === claimFilter)
        .map((claim: any) => (
          <Card key={claim.id} size="small" style={{ marginBottom: 8 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12 }}>
              <div>
                <div style={{ fontSize: 12.5 }}>{claim.text}</div>
                <div style={{ marginTop: 5, fontSize: 10.5, color: '#8a948e' }}>
                  {claim.evidenceId ? <Tag>{claim.evidenceId}</Tag> : <Tag color="red">无证据</Tag>}
                  {EVIDENCE_LABEL[claim.sourceType] || claim.sourceType} · 置信度 {claim.confidence}
                </div>
              </div>
              <Tag color={claim.status === 'VERIFIED' ? 'green' : 'gold'}>{claim.status}</Tag>
            </div>
          </Card>
        ))}
    </div>
  );

  const imagesTab = (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 10 }}>
      {content.imagePlan.map((item: any) => (
        <Card key={item.id} size="small">
          <Typography.Text strong>{item.type}</Typography.Text>
          <div style={{ fontSize: 10.5, color: '#8a948e', marginTop: 3 }}>{item.spec}</div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 8 }}>
            <Tag color={item.status === '已有素材' ? 'green' : item.status === '兜底生成' ? 'orange' : 'gold'}>{item.status}</Tag>
          </div>
        </Card>
      ))}
    </div>
  );

  return (
    <div className="ops-page">
      <PageHead
        eyebrow="CONTENT STUDIO"
        title="内容创作"
        sub="关键词三榜 → Listing 草稿 → Claims 证据 → 图片计划；所有数字必须能回溯源到 spec_table。"
        actions={
          <>
            <Select
              value={productId}
              style={{ width: 220 }}
              onChange={(value) => { setProductId(value); setTab('keywords'); }}
              options={DATA.products.map((item: any) => ({ value: item.id, label: `${item.title}（${item.site}）` }))}
            />
            <Button icon={<ReloadOutlined />} loading={regenerating} onClick={regenerate}>重新生成</Button>
            <Button type="primary" icon={<ScanOutlined />} loading={linting} onClick={runLint}>运行校验</Button>
          </>
        }
      />

      <StatGrid
        items={[
          { label: '关键词覆盖', value: `${allKeywords.filter((item: any) => item.coverage).length}/${allKeywords.length}`, suffix: '个', meta: '主词 / 副词 / 长尾' },
          { label: 'Claims', value: content.claims.length, suffix: '条', meta: unverified ? `${unverified} 条未证实` : '全部已绑定证据' },
          { label: 'Lint 问题', value: issueCount, suffix: '个', meta: 'ERROR 会阻断进入 G4' },
          { label: '当前版本', value: `r${content.revision}`, suffix: '版', meta: '重新生成递增版本' },
        ]}
      />

      <Card size="small" style={{ marginBottom: 14 }}>
        <Space wrap>
          <Tag color="blue">Skill 链路</Tag>
          {content.route.map((skill: string) => <Tag key={skill} color="default">{skill}</Tag>)}
          <Typography.Text type="secondary">由 Skill Router 选择</Typography.Text>
        </Space>
      </Card>

      <Card>
        <Tabs
          activeKey={tab}
          onChange={setTab}
          items={[
            {
              key: 'keywords',
              label: '关键词',
              children: (
                <Row gutter={12}>
                  <Col xs={24} lg={8}>{keywordCard('主词 · Primary', keywords.primary)}</Col>
                  <Col xs={24} lg={8}>{keywordCard('副词 · Secondary', keywords.secondary)}</Col>
                  <Col xs={24} lg={8}>{keywordCard('长尾 · Long Tail', keywords.longTail)}</Col>
                </Row>
              ),
            },
            { key: 'listing', label: 'Listing 草稿', children: listingTab },
            { key: 'claims', label: `Claims 证据（${content.claims.length}）`, children: claimsTab },
            { key: 'images', label: `图片计划（${content.imagePlan.length}）`, children: imagesTab },
          ]}
        />
      </Card>
    </div>
  );
}

/* ---------- 任务模式：真实 listing_draft ---------- */

const DRAFT_STATUS_LABEL: Record<string, string> = {
  DRAFT: '草稿',
  APPROVED: '已确认',
  PUBLISHED: '已发布',
};

export default function ContentPage() {
  const [params] = useSearchParams();
  const taskId = params.get('task') || '';
  const { product } = useProduct();
  if (taskId) {
    return <TaskContentPage taskId={taskId} />;
  }
  return <ContentLanding currentTaskId={product?.taskId} />;
}

function ContentLanding({ currentTaskId }: { currentTaskId?: string }) {
  const { message } = App.useApp();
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
    <div className="ops-page">
      <PageHead
        eyebrow="TASK CONTENT"
        title="内容创作"
        sub="选择任务进入 Listing 文案板；也可以在顶部「关联板块」里按当前商品直接打开"
        actions={
          <Space>
            {currentTaskId ? (
              <Button type="primary" onClick={() => navigate(`/content?task=${currentTaskId}`)}>
                继续当前商品任务
              </Button>
            ) : null}
            <Link className="btn" to="/tasks">
              商品任务
            </Link>
          </Space>
        }
      />
      <Card title="选择任务">
        <Table
          rowKey="id"
          loading={loading}
          dataSource={tasks}
          pagination={{ pageSize: 8, showSizeChanger: false }}
          onRow={(record: any) => ({
            onClick: () => navigate(`/content?task=${record.id}`),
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
              width: 120,
              render: (_: any, record: any) => `${record.platform} / ${record.site}`,
            },
            {
              title: '状态',
              dataIndex: 'status',
              width: 110,
              render: (value: string) => (
                <Tag color={value === 'COMPLETED' ? 'green' : value === 'FAILED' ? 'red' : 'gold'}>
                  {value}
                </Tag>
              ),
            },
            {
              title: '版本',
              dataIndex: 'content_revision',
              width: 80,
              render: (value: number) => `r${value}`,
            },
            {
              title: '更新时间',
              dataIndex: 'updated_at',
              width: 170,
              render: (value: string) => value?.replace('T', ' ').slice(0, 19),
            },
            {
              title: '操作',
              width: 80,
              render: (_: any, record: any) => <Link to={`/content?task=${record.id}`}>打开</Link>,
            },
          ]}
        />
      </Card>
    </div>
  );
}

function TaskContentPage({ taskId }: { taskId: string }) {
  const { message } = App.useApp();
  const [task, setTask] = useState<any>(null);
  const [state, setState] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState('listing');
  const [claimFilter, setClaimFilter] = useState('ALL');
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    title: '',
    bullets: '',
    description: '',
    searchTerms: '',
    aplus: '',
  });

  const load = async () => {
    setLoading(true);
    try {
      const [taskData, stateData] = await Promise.all([api.getTask(taskId), api.getState(taskId)]);
      setTask(taskData);
      setState(stateData);
    } catch (error: any) {
      message.error(errorText(error, '加载任务内容失败'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [taskId]);

  const draft = state?.state?.listing_draft;

  if (!draft) {
    return (
      <div className="ops-page">
        <PageHead
          eyebrow="TASK CONTENT"
          title="内容创作"
          sub={`任务 ${taskId} · 读取任务状态里的 listing_draft`}
          actions={
            <>
              <Link className="btn" to={`/tasks/${taskId}`}>
                返回任务详情
              </Link>
              <Button icon={<ReloadOutlined />} onClick={load} loading={loading}>
                刷新
              </Button>
            </>
          }
        />
        <Card>
          <Empty description={loading ? '正在读取 Listing 草稿…' : '这个任务还没有 Listing 草稿，先运行 AI 链路'} />
        </Card>
      </div>
    );
  }

  const startEdit = () => {
    setForm({
      title: draft.title || '',
      bullets: (draft.bullet_points || []).join('\n'),
      description: draft.description || '',
      searchTerms: draft.search_terms || '',
      aplus: (draft.a_plus_outline || []).join('\n'),
    });
    setEditing(true);
  };

  const saveEdit = async () => {
    if (!form.title.trim()) {
      message.warning('标题不能为空');
      return;
    }
    setSaving(true);
    try {
      await api.updateContent(taskId, {
        title: form.title.trim(),
        bullet_points: form.bullets
          .split('\n')
          .map((item) => item.trim())
          .filter(Boolean),
        description: form.description.trim(),
        search_terms: form.searchTerms.trim(),
        a_plus_outline: form.aplus
          .split('\n')
          .map((item) => item.trim())
          .filter(Boolean),
      });
      message.warning('已保存为新版本，审核已标记过期，请回任务详情重新审核');
      setEditing(false);
      await load();
    } catch (error: any) {
      message.error(errorText(error, '保存失败'));
    } finally {
      setSaving(false);
    }
  };

  const claims: any[] = draft.claims || [];  const lint: any[] = draft.lint_issues || [];
  const bullets: string[] = draft.bullet_points || [];
  const aplus: string[] = draft.a_plus_outline || [];
  const unverified = claims.filter((claim) => claim.status === 'UNVERIFIED').length;
  const errors = lint.filter((item) => item.level === 'ERROR').length;
  const searchBytes =
    typeof TextEncoder !== 'undefined' ? new TextEncoder().encode(draft.search_terms || '').length : (draft.search_terms || '').length;

  const filteredClaims = claims.filter(
    (claim) => claimFilter === 'ALL' || claim.status === claimFilter,
  );

  const listingTab = (
    <Space direction="vertical" size={12} style={{ width: '100%' }}>
      {task?.status === 'REVIEW_STALE' ? (
        <Alert
          type="warning"
          showIcon
          message={`当前内容 r${draft.content_revision} 尚未通过审核`}
          description="保存后会标记审核过期；到任务详情点「重新审核」通过后才能上架。"
          action={
            <Link className="btn" to={`/tasks/${taskId}`}>
              去任务重新审核
            </Link>
          }
        />
      ) : null}
      {editing ? (
        <Alert
          type="info"
          showIcon
          message={`保存会生成新版本 r${(draft.content_revision || 1) + 1} 并重跑 Lint`}
          description="保存后当前审核报告会标记为过期，需要回任务详情重新审核，不能直接上架。"
        />
      ) : null}
      <Card
        size="small"
        title="标题"
        extra={<span className="ops-mono">{(editing ? form.title : draft.title || '').length} / 200</span>}
      >
        {editing ? (
          <Input
            value={form.title}
            maxLength={300}
            showCount
            onChange={(event) => setForm((prev) => ({ ...prev, title: event.target.value }))}
          />
        ) : (
          <div style={{ fontSize: 15, fontWeight: 600, lineHeight: 1.5 }}>{draft.title}</div>
        )}
      </Card>
      <Card size="small" title={`五点描述（${editing ? form.bullets.split('\n').filter((item) => item.trim()).length : bullets.length}）`}>
        {editing ? (
          <>
            <Input.TextArea
              rows={6}
              value={form.bullets}
              placeholder="每行一条卖点"
              onChange={(event) => setForm((prev) => ({ ...prev, bullets: event.target.value }))}
            />
            <div className="hint" style={{ marginTop: 6 }}>每行一条，建议保持 5 条</div>
          </>
        ) : (
          <ol style={{ paddingLeft: 20, margin: 0, lineHeight: 1.8 }}>
            {bullets.map((bullet, index) => (
              <li key={index} style={{ marginBottom: 4 }}>{bullet}</li>
            ))}
          </ol>
        )}
      </Card>
      <Card size="small" title="描述">
        {editing ? (
          <Input.TextArea
            rows={5}
            value={form.description}
            onChange={(event) => setForm((prev) => ({ ...prev, description: event.target.value }))}
          />
        ) : (
          <p style={{ margin: 0, lineHeight: 1.75, whiteSpace: 'pre-wrap' }}>{draft.description}</p>
        )}
      </Card>
      <Row gutter={12}>
        <Col xs={24} lg={14}>
          <Card size="small" title="Search Terms" extra={<span className="ops-mono">{searchBytes} / 250 bytes</span>}>
            {editing ? (
              <Input.TextArea
                rows={3}
                value={form.searchTerms}
                onChange={(event) => setForm((prev) => ({ ...prev, searchTerms: event.target.value }))}
              />
            ) : (
              <div style={{ fontFamily: 'Cascadia Code, Consolas, monospace', fontSize: 12 }}>
                {draft.search_terms || '—'}
              </div>
            )}
          </Card>
        </Col>
        <Col xs={24} lg={10}>
          <Card size="small" title={`A+ 大纲（${aplus.length}）`}>
            {editing ? (
              <>
                <Input.TextArea
                  rows={4}
                  value={form.aplus}
                  placeholder="每行一个模块"
                  onChange={(event) => setForm((prev) => ({ ...prev, aplus: event.target.value }))}
                />
                <div className="hint" style={{ marginTop: 6 }}>每行一个模块</div>
              </>
            ) : aplus.length ? (
              <ol style={{ paddingLeft: 18, margin: 0, lineHeight: 1.75 }}>
                {aplus.map((item, index) => (
                  <li key={index}>{item}</li>
                ))}
              </ol>
            ) : (
              <span className="ops-mono">未生成</span>
            )}
          </Card>
        </Col>
      </Row>
    </Space>
  );

  const claimsTab = (
    <div>
      <Segmented
        style={{ marginBottom: 12 }}
        value={claimFilter}
        onChange={(value) => setClaimFilter(String(value))}
        options={[
          { label: `全部 ${claims.length}`, value: 'ALL' },
          { label: `已证实 ${claims.filter((claim) => claim.status === 'VERIFIED').length}`, value: 'VERIFIED' },
          { label: `未证实 ${unverified}`, value: 'UNVERIFIED' },
        ]}
      />
      <Table
        size="small"
        rowKey="claim_id"
        pagination={false}
        dataSource={filteredClaims}
        columns={[
          { title: '字段', dataIndex: 'field', width: 140 },
          { title: '声明', dataIndex: 'text' },
          {
            title: '状态',
            dataIndex: 'status',
            width: 110,
            render: (value: string) => <Tag color={value === 'VERIFIED' ? 'green' : 'gold'}>{value}</Tag>,
          },
          {
            title: '证据',
            width: 90,
            render: (_: any, record: any) => `${record.evidence_ids?.length || 0} 条`,
          },
        ]}
      />
      {unverified ? (
        <Alert
          style={{ marginTop: 10 }}
          type="warning"
          showIcon
          message={`${unverified} 条声明未绑定证据，G4 会拦截`}
          description="补充事实或删除对应卖点后再进入内容审核。"
        />
      ) : null}
    </div>
  );

  const lintTab = (
    <div>
      {lint.length ? (
        <Table
          size="small"
          rowKey={(record: any) => `${record.code}-${record.field}`}
          pagination={false}
          dataSource={lint}
          columns={[
            {
              title: '级别',
              dataIndex: 'level',
              width: 100,
              render: (value: string) => (
                <Tag color={value === 'ERROR' ? 'red' : value === 'WARNING' ? 'gold' : 'green'}>{value}</Tag>
              ),
            },
            { title: '代码', dataIndex: 'code', width: 180 },
            { title: '字段', dataIndex: 'field', width: 140 },
            { title: '问题', dataIndex: 'message' },
          ]}
        />
      ) : (
        <Alert type="success" showIcon message="Lint 通过：没有 ERROR / WARNING" />
      )}
      <div className="hint" style={{ marginTop: 8 }}>
        Lint 由任务链路生成；修改文案请回到任务详情重跑 AI 链路。
      </div>
    </div>
  );

  return (
    <div className="ops-page">
      <PageHead
        eyebrow="TASK CONTENT"
        title="内容创作"
        sub={`${task?.product_name || taskId} · r${draft.content_revision || 1} · ${draft.platform || ''}/${draft.locale || ''} · 直接读取任务 listing_draft`}
        actions={
          <>
            <Link className="btn" to={`/tasks/${taskId}`}>
              返回任务详情
            </Link>
            <Link className="btn" to={`/materials?task=${taskId}`}>
              素材库
            </Link>
            {editing ? (
              <>
                <Button onClick={() => setEditing(false)} disabled={saving}>
                  取消
                </Button>
                <Button type="primary" loading={saving} onClick={saveEdit}>
                  保存并重跑 Lint
                </Button>
              </>
            ) : (
              <Button onClick={startEdit}>编辑文案</Button>
            )}
            <Button icon={<ReloadOutlined />} onClick={load} loading={loading}>
              刷新
            </Button>
          </>
        }
      />

      <StatGrid
        items={[
          {
            label: '标题长度',
            value: (draft.title || '').length,
            suffix: '/ 200',
            meta: '超长会被平台截断',
          },
          { label: '五点描述', value: bullets.length, suffix: '条', meta: '来自 Listing 创作节点' },
          {
            label: 'Claims',
            value: claims.length,
            suffix: '条',
            meta: unverified ? `${unverified} 条未证实` : '全部绑定证据',
          },
          {
            label: 'Lint 问题',
            value: lint.length,
            suffix: '个',
            meta: errors ? `${errors} 个 ERROR 会阻断` : '无阻断项',
          },
        ]}
      />

      <Card size="small" style={{ marginBottom: 14 }}>
        <Space wrap>
          <Tag color="blue">任务内容</Tag>
          <Tag color={draft.status === 'DRAFT' ? 'gold' : 'green'}>
            {DRAFT_STATUS_LABEL[draft.status] || draft.status || '草稿'}
          </Tag>
          <Tag>r{draft.content_revision || 1}</Tag>
          <Tag>{draft.draft_id || '—'}</Tag>
          <Typography.Text type="secondary">
            内容来自任务 State；素材 need 在同任务的素材库里可人工确认
          </Typography.Text>
        </Space>
      </Card>

      <Card>
        <Tabs
          activeKey={tab}
          onChange={setTab}
          items={[
            { key: 'listing', label: 'Listing 正文', children: listingTab },
            { key: 'claims', label: `Claims 证据（${claims.length}）`, children: claimsTab },
            { key: 'lint', label: `Lint（${lint.length}）`, children: lintTab },
          ]}
        />
      </Card>
    </div>
  );
}
