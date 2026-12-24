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
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { useProduct } from '../product-context';
import { PageHead, StatGrid, StatusTag } from './ui';
import './ops.css';
import './contentStudio.css';
import { lines, measure, needsFacts } from './contentChecks';
import { stageOfTask } from '../task-progress';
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
  READY_FOR_REVIEW: '待审核',
  DRAFT: '草稿',
  APPROVED: '已确认',
  PUBLISHED: '已发布',
};

export default function ContentPage() {
  const [params] = useSearchParams();
  const taskId = params.get('task') || '';
  const { product } = useProduct();
  if (taskId) {
    return <TaskContentPage key={taskId} taskId={taskId} />;
  }
  return <ContentLanding currentTaskId={product?.taskId} />;
}

function ContentLanding({ currentTaskId }: { currentTaskId?: string }) {
  const { message } = App.useApp();
  const [query,setQuery] = useState('');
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
        sub="选择商品，编辑上架文案并核对卖点证据。"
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
      <Card title="选择任务" extra={<Input allowClear placeholder="搜索商品或任务编号" value={query} onChange={e=>setQuery(e.target.value)} />}>
        <Table
          rowKey="id"
          loading={loading}
          dataSource={tasks.filter(t=>[t.product_name,t.id].join(' ').toLowerCase().includes(query.trim().toLowerCase()))}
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
  const { setProduct } = useProduct();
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

  useEffect(() => {
    if (task?.id === taskId) setProduct({
      taskId, name: task.product_name || task.id, category: task.category,
      site: task.site, candidateId: task.candidate_id, stage: stageOfTask(task),
    })
  }, [task,taskId])

  const draft = state?.state?.listing_draft;
  const [generating, setGenerating] = useState(false)
  const [notice, setNotice] = useState('')
  const [origin, setOrigin] = useState('')
  const generation = useRef(0)
  const autoStarted = useRef(false)
  const locked = ['CANCELLED','REJECTED'].includes(task?.status)

  const fillEditor = (copy: any) => {
    setForm({
      title: copy.title || '',
      bullets: (copy.bullet_points || []).join('\n'),
      description: copy.description || '',
      searchTerms: copy.search_terms || '',
      aplus: (copy.a_plus_outline || []).join('\n'),
    })
    setTab('listing')
    setEditing(true)
  }
  const generate = async () => {
    if (!draft || editing || generating || locked || saving) return
    const id = ++generation.current
    setGenerating(true)
    setNotice('')
    try {
      const result = await api.previewContent(taskId)
      if (id !== generation.current) return
      if (result.revision !== draft.content_revision) {
        setNotice('已有新版本，请刷新后再生成。')
        return
      }
      setOrigin(result.source)
      fillEditor(result.copy)
    } catch (error) {
      if (id === generation.current) setNotice(errorText(error,'生成失败，原稿已保留，请重试或手动编辑。'))
    } finally {
      if (id === generation.current) setGenerating(false)
    }
  }
  useEffect(() => {
    if (!draft || loading || autoStarted.current || locked || editing) return
    autoStarted.current = true
    const incomplete = !draft.bullet_points?.length ||
      draft.bullet_points.some((s:string)=>needsFacts(s)) || needsFacts(draft.description || '')
    if (draft.content_revision === 1 && incomplete && task?.status !== 'COMPLETED' &&
        !['APPROVED','PUBLISHED'].includes(draft.status)) void generate()
  }, [draft,loading,locked,editing])


  if (!draft) {
    return (
      <div className="ops-page">
        <PageHead
          eyebrow="TASK CONTENT"
          title="内容创作"
          sub={`${task?.product_name || taskId} · 商品文案`}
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
    if (locked) return
    generation.current++
    setGenerating(false)
    setNotice('')
    setOrigin('')
    fillEditor(draft)
  };

  const saveEdit = async () => {
    if (!form.title.trim()) {
      message.warning('标题不能为空');
      return;
    }
    if (lines(form.bullets).length !== 5 || !form.description.trim() ||
        measure(form.title, '').characters > 200 || lines(form.aplus).length > 10 ||
        form.description.trim().length > 8000 || form.searchTerms.trim().length > 1000) {
      message.warning('请填写 5 条卖点和商品描述。标题最多 200 字符，描述 8000，搜索词 1000，A+ 最多 10 条。')
      return
    }
    setSaving(true);
    try {
      await api.updateContent(taskId, {
        expected_revision: draft.content_revision,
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

  const claims: any[] = draft.claims || [];
  const lint: any[] = draft.lint_issues || [];
  const bullets: string[] = draft.bullet_points || [];
  const aplus: string[] = draft.a_plus_outline || [];
  const unverified = claims.filter((claim) => claim.status === 'UNVERIFIED').length;
  const errors = lint.filter((item) => item.level === 'ERROR').length;
  const filteredClaims = claims.filter(
    (claim) => claimFilter === 'ALL' || claim.status === claimFilter,
  );

  const title = editing ? form.title : draft.title || ''
  const description = editing ? form.description : draft.description || ''
  const terms = editing ? form.searchTerms : draft.search_terms || ''
  const outline = editing ? form.aplus : aplus.join('\n')
  const points: string[] = editing ? form.bullets.split('\n') : [...bullets]
  while (points.length < 5) points.push('')
  const { characters, bytes } = measure(title, terms)
  const amazon = draft.platform?.toLowerCase() === 'amazon'
  const brief = state.state.product_brief
  const rev = draft.content_revision || 1
  const missing = points.filter(needsFacts).length
  const checks: [string, string, string, boolean][] = [
    ['title', '商品标题', characters + (amazon ? ' / 200 字符' : ' 字符'), needsFacts(title) || (amazon && characters > 200)],
    ['bullets', '商品卖点', missing ? missing + ' 条待补' : points.length + ' 条', missing > 0],
    ['description', '商品描述', needsFacts(description) ? '待补充' : '已填写', needsFacts(description)],
    ['searchTerms', '搜索词', bytes + (amazon ? ' / 250 字节' : ' 字节'), !bytes || (amazon && bytes > 250)],
    ['aplus', 'A+ 大纲', lines(outline).length + ' 个模块', needsFacts(outline)],
  ]
  const gaps = checks.filter(c => c[3])
  const jump = (id: string) => {
    setTab('listing')
    requestAnimationFrame(() => {
      const node = document.getElementById('copy-' + id)
      node?.scrollIntoView({block: 'center', behavior: 'smooth'})
      node?.querySelector('textarea')?.focus({preventScroll:true})
    })
  }
  const field = (key: 'title'|'description'|'searchTerms'|'aplus', value: string, rows = 2) =>
    editing ? <Input.TextArea aria-label={checks.find(c => c[0] === key)?.[1]} autoSize={{ minRows: rows }}
      disabled={saving} value={value} onChange={e => setForm({...form, [key]: e.target.value})} /> :
      <div className="copy-text">{value || '尚未填写'}</div>

  const listingTab = <div className="copy-document">
    {checks.map(([id,label,metric,warning],i) =>
      <section id={'copy-'+id} key={id}>
        <div className="copy-label"><b><em>0{i+1}</em>{label}</b><span className={warning?'copy-warn':''}>{metric}</span></div>
        {id==='bullets' ? points.map((point,index) =>
          <div key={index} className={'copy-point'+(needsFacts(point)?' incomplete':'')}>
            <b>{index+1}</b>
            {editing ? <Input.TextArea aria-label={'卖点 '+(index+1)} disabled={saving} autoSize={{minRows:1}}
              placeholder="填写已核实的商品特性及使用价值" value={point}
              onChange={e=>{
                const next = [...points]
                next[index]=e.target.value.replace(/[\r\n]+/g,' ')
                setForm({...form,bullets:next.join('\n')})
              }}/> : <span>{point || '待填写卖点'}</span>}
            {needsFacts(point) && <small>待补</small>}
          </div>) :
          id==='title' ? field('title',title) :
          id==='description' ? field('description',description,4) :
          id==='searchTerms' ? field('searchTerms',terms) : field('aplus',outline,3)}
      </section>)}
  </div>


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
        <Alert type="success" showIcon message="已保存版本没有记录校验问题" />
      )}
      <div className="hint" style={{ marginTop: 8 }}>
        平台校验只检查已配置的规则。保存新版后会重新校验，仍需人工审核。
      </div>
    </div>
  );

  return (
    <div className="ops-page copy-studio">
      <div className="copy-top">
        <div>
          <div className="copy-meta">内容创作　/　{draft.platform || task?.platform} · {draft.locale}　/　版本 r{rev}</div>
          <h1>{task?.product_name || taskId}</h1>
        </div>
        <Space wrap>
          {editing ? <>
            <Button disabled={saving} onClick={()=>{setEditing(false);setOrigin('')}}>{origin?'放弃生成稿':'取消编辑'}</Button>
            <Button type="primary" disabled={!title.trim()} loading={saving} onClick={saveEdit}>保存新版并校验</Button>
          </> : <>
            <Button icon={<ReloadOutlined />} aria-label="刷新文案" disabled={generating} loading={loading} onClick={load}/>
            <Link to="/content">切换任务</Link>
            <Link to={'/amazon?task='+taskId}>预览 Listing</Link>
            <Button disabled={loading||locked} onClick={startEdit}>手动编辑</Button>
            <Button type="primary" disabled={loading||locked} loading={generating} onClick={generate}>AI 生成文案</Button>
          </>}
        </Space>
      </div>
      {generating && <Alert type="info" showIcon message="正在根据商品资料生成标题、五点卖点、描述、搜索词和 A+ 大纲。可切换到手动编辑，原稿保持不变。" />}
      {notice && <Alert type="warning" showIcon message={notice}/>}
      {editing && origin && <Alert type={origin==='model'?'success':'warning'} showIcon
        message={origin==='model'?'AI 初稿已生成 · 可直接修改，尚未保存':'AI 暂不可用或输出不合要求 · 已使用商品模板，可直接修改，尚未保存'}
        description="请核实商品事实和用法。证据与校验仍属于上一版，保存后需重新审核。"/>}
      {editing && !origin && <Alert type="info" showIcon message={title.trim() ?
        '编辑中 · 保存将生成 r'+(rev+1)+' 并重新校验，原审核将失效。离开前请保存。' : '请填写商品标题。'}/>}
      {gaps.length > 0 && <div className="copy-shortcuts">
        <strong>待处理</strong>
        {gaps.map(([id, label, metric]) =>
          <button key={id} disabled={locked || loading || saving} onClick={()=>{if(!editing)startEdit();jump(id)}}>
            {label} · {metric} ›
          </button>)}
      </div>}
      <div className="copy-layout">
        <div className="copy-panel">
          <Tabs activeKey={tab} onChange={setTab} items={[
            {key:'listing',label:'商品文案',children:listingTab},
            {key:'claims',label:'卖点证据 ('+claims.length+')',children:claimsTab},
            {key:'lint',label:'平台校验 ('+lint.length+')',children:lintTab},
          ]}/>
        </div>
        <div className="copy-side">
          <div className="copy-panel">
            <div className="copy-label"><b>文案自查</b><span className={gaps.length?'copy-warn':''}>{gaps.length ? gaps.length+' 项需处理':'已填写'}</span></div>
            <div className="copy-meter">{checks.map(([id,,,bad])=><i key={id} className={bad?'gap':''}/>)}</div>
            {checks.map(([id,label,metric,bad])=>
              <button className="copy-check" key={id} onClick={()=>jump(id)}>
                <span>{label}</span><span className={bad?'copy-warn':''}>{metric}　›</span>
              </button>)}
            <p>{gaps.length?'请核对空白、占位文字和长度提示。仅填写有依据的商品信息。':'自查仅覆盖空白、常见占位文字和长度，仍需核实事实。'}</p>
            {gaps.length>0 && <Button block disabled={locked||saving||loading} onClick={()=>{if(!editing)startEdit();jump(gaps[0][0])}}>处理第一项</Button>}
          </div>
          <div className="copy-panel">
            <div className="copy-label"><b>审核与校验</b><Tag>{task?.status==='REVIEW_STALE'?'需复审':DRAFT_STATUS_LABEL[draft.status]||'待审核'}</Tag></div>
            <p>{editing?'以下为已保存版本，当前编辑尚未校验。':'校验仅反映已保存版本，不代表资料齐全。'}</p>
            <button className="copy-check" onClick={()=>setTab('claims')}>卖点证据<span>{unverified} 条未证实　›</span></button>
            <button className="copy-check" onClick={()=>setTab('lint')}>平台校验<span className={errors?'copy-warn':''}>{errors} 项错误 · {lint.length} 项记录　›</span></button>
            {!editing && <div className="copy-links"><Link to={'/tasks/'+taskId}>前往任务审核 →</Link><Link to={'/materials?task='+taskId}>素材库</Link></div>}
          </div>
          {brief && <div className="copy-panel"><b>商品资料</b>
            {['目标用户','核心卖点','使用场景','包装清单'].map((label,i)=>{
              const raw=[brief.target_user,brief.core_selling_point,brief.usage_scenarios,brief.package_content][i]
              const value=Array.isArray(raw)?raw.join(' · '):String(raw||'')
              return <p key={label}>{label}<br/><strong>{needsFacts(value)?'待核实':value}</strong></p>
            })}
          </div>}
        </div>
      </div>
    </div>
  )
}
