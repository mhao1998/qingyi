/** 详情页的五个内容页签：Listing / 素材 / 审核 / 证据与事件 / 内容包。 */
import { DownloadOutlined } from '@ant-design/icons';
import {
  Alert,
  Button,
  Card,
  Collapse,
  Descriptions,
  Divider,
  Empty,
  Space,
  Steps,
  Table,
  Tag,
  Typography,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { Link } from 'react-router-dom';
import { complianceStatusLabel } from '../../status';
import type {
  EvidenceItem,
  ListingDraft,
  MaterialMatch,
  ReviewIssue,
  RunEvent,
} from '../../types';

const { Text, Title } = Typography;

interface ListingTabProps {
  taskId: string;
  draft?: ListingDraft;
  listingImages: any[];
  report: Record<string, any>;
  amazonRun?: Record<string, any>;
  stale: boolean;
  onRereview: () => void;
  onDownloadZip: (runId: string) => void;
  onNavigate: (path: string) => void;
}

export function ListingTab({
  taskId,
  draft,
  listingImages,
  report,
  amazonRun,
  stale,
  onRereview,
  onDownloadZip,
  onNavigate,
}: ListingTabProps) {
  if (!draft) return <Empty description="还没有 Listing" />;

  const imageMaxRule = (report.rules || []).find((rule: any) => String(rule.id).includes('images.max'));
  const imageRecommendRule = (report.rules || []).find((rule: any) =>
    String(rule.id).includes('images.recommended'),
  );

  return (
    <Space direction="vertical" style={{ width: '100%' }} size="middle">
      {stale ? (
        <Alert
          type="warning"
          showIcon
          message={`内容已更新到 r${draft.content_revision}，当前审核报告已过期`}
          description="原合规报告只覆盖旧版本。请重新审核后再导出或上架，避免用未审文案发布。"
          action={
            <Button size="small" type="primary" onClick={onRereview}>
              重新审核
            </Button>
          }
        />
      ) : null}
      {amazonRun ? (
        <Alert
          type="success"
          showIcon
          message={`Amazon 上架包：${amazonRun.run_id}`}
          description={`${amazonRun.title || ''} · ${amazonRun.linked_at || ''}`}
          action={
            <Space size={6}>
              <Button size="small" onClick={() => onNavigate(`/amazon?task=${taskId}`)}>
                打开上架页
              </Button>
              <Button size="small" onClick={() => onDownloadZip(amazonRun.run_id)}>
                下载 ZIP
              </Button>
            </Space>
          }
        />
      ) : null}
      <Card
        size="small"
        title={`Listing 图片清单（${listingImages.length} 张）`}
        extra={
          <Space size={4}>
            {imageMaxRule ? <Tag>上限 {imageMaxRule.value} 张</Tag> : null}
            {imageRecommendRule ? (
              <Tag color={listingImages.length >= Number(imageRecommendRule.value) ? 'green' : 'gold'}>
                建议 {imageRecommendRule.value} 张
              </Tag>
            ) : null}
          </Space>
        }
      >
        {listingImages.length ? (
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            {listingImages.map((image: any, index: number) => (
              <div
                key={image.asset_id || index}
                style={{ width: 132, border: '1px solid #eeeae0', borderRadius: 10, padding: 8 }}
              >
                <div
                  style={{
                    height: 84,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    background: '#faf8f3',
                    borderRadius: 6,
                    overflow: 'hidden',
                  }}
                >
                  {image.asset?.url ? (
                    <img
                      src={image.asset.url}
                      alt={image.role}
                      style={{ maxWidth: '100%', maxHeight: '100%' }}
                    />
                  ) : (
                    <Text type="secondary" style={{ fontSize: 11 }}>无预览</Text>
                  )}
                </div>
                <div style={{ marginTop: 6, fontSize: 11.5, fontWeight: 600 }}>
                  {index + 1}. {image.role}
                </div>
                <div className="ops-mono" style={{ fontSize: 10.5, color: '#8a948e' }}>
                  {image.width}×{image.height}
                </div>
                <div
                  className="ops-mono"
                  title={image.asset_id}
                  style={{
                    fontSize: 10.5,
                    color: '#8a948e',
                    whiteSpace: 'nowrap',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                  }}
                >
                  {image.asset_id}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <Empty description="还没有图片素材匹配结果，图片规则会按「待补」处理" />
        )}
      </Card>
      <Card
        title={`Listing r${draft.content_revision}`}
        extra={
          <Space size={6}>
            <Tag>{draft.status}</Tag>
            <Button size="small" onClick={() => onNavigate(`/content?task=${taskId}`)}>
              在内容创作打开
            </Button>
          </Space>
        }
      >
        <Title level={5}>{draft.title}</Title>
        <ol>
          {draft.bullet_points.map((bullet, index) => (
            <li key={index} style={{ marginBottom: 6 }}>{bullet}</li>
          ))}
        </ol>
        <Divider />
        <Text strong>描述</Text>
        <p>{draft.description}</p>
        <Text strong>Search Terms</Text>
        <p>{draft.search_terms}</p>
      </Card>
      <Card title={`Claims（${draft.claims?.length || 0}）`}>
        <Table
          size="small"
          rowKey="claim_id"
          pagination={false}
          dataSource={draft.claims}
          columns={[
            { title: '字段', dataIndex: 'field', width: 160 },
            { title: '声明', dataIndex: 'text' },
            { title: '状态', dataIndex: 'status', width: 100 },
            { title: '证据数', width: 80, render: (_, record) => record.evidence_ids?.length || 0 },
          ]}
        />
      </Card>
      <Card title={`Lint（${draft.lint_issues?.length || 0}）`}>
        {draft.lint_issues?.length ? (
          <Table
            size="small"
            rowKey={(record) => `${record.code}-${record.field}`}
            pagination={false}
            dataSource={draft.lint_issues}
            columns={[
              { title: '级别', dataIndex: 'level', width: 90 },
              { title: '代码', dataIndex: 'code', width: 180 },
              { title: '字段', dataIndex: 'field', width: 160 },
              { title: '问题', dataIndex: 'message' },
            ]}
          />
        ) : (
          <Empty description="没有 lint 问题" />
        )}
      </Card>
    </Space>
  );
}

interface MaterialTabProps {
  materials: MaterialMatch[];
  materialReview?: Record<string, any>;
  advice?: Array<Record<string, any>>;
  adviceSource?: string;
  nodeStatus: (node: string) => string;
  onOpenMaterials: () => void;
  onRegenerate: (needId: string) => void;
}

export function MaterialTab({
  materials,
  materialReview,
  advice,
  adviceSource,
  nodeStatus,
  onOpenMaterials,
  onRegenerate,
}: MaterialTabProps) {
  const materialColumns: ColumnsType<MaterialMatch> = [
    { title: 'need_id', dataIndex: 'need_id', width: 130 },
    {
      title: '状态',
      dataIndex: 'status',
      width: 110,
      render: (value: string) => (
        <Tag color={value === 'MATCHED' ? 'green' : 'orange'}>{value}</Tag>
      ),
    },
    { title: '素材类型', dataIndex: 'asset_type', width: 150 },
    { title: 'material_id', dataIndex: 'material_id', render: (value: string | null) => value || '-' },
    { title: '精排分', dataIndex: 'rerank_score', width: 90 },
    {
      title: '候选',
      width: 80,
      render: (_, record) => record.candidates?.length || 0,
    },
    {
      title: '操作',
      width: 100,
      render: (_, record) => (
        <Button size="small" onClick={() => onRegenerate(record.need_id)}>
          重做
        </Button>
      ),
    },
  ];

  return (
    <Space direction="vertical" style={{ width: '100%' }} size="middle">
      {advice?.length ? (
        <Card
          size="small"
          title="选片建议"
          extra={<Text type="secondary">{adviceSource || '规则生成 · 人工确认'}</Text>}
        >
          <Space direction="vertical" style={{ width: '100%' }} size={8}>
            {advice.map((item, index) => (
              <Alert
                key={String(item.code || index)}
                type={item.level === 'warning' ? 'warning' : 'info'}
                showIcon
                message={String(item.title || '')}
                description={String(item.detail || '')}
              />
            ))}
          </Space>
        </Card>
      ) : null}
      <Card
        size="small"
        title="RAG 子图（LangGraph）"
        extra={<Tag color="orange">不是 GraphRAG</Tag>}
      >
        <Space wrap size={8} style={{ marginBottom: 8 }}>
          {[
            ['analyze_material_needs', 'need 分析'],
            ['match_materials', '混合召回 + 精排'],
            ['finalize_materials', '素材任务'],
          ].map(([node, label], index) => (
            <Space key={node} size={4}>
              {index > 0 ? <Text type="secondary">→</Text> : null}
              <Tag color={nodeStatus(node) === '完成' ? 'green' : nodeStatus(node) === '失败' ? 'red' : 'default'}>
                {label}
              </Tag>
              <Text type="secondary">{nodeStatus(node)}</Text>
            </Space>
          ))}
        </Space>
        <Text type="secondary">
          内部检索：need 分析 → BM25 + 词频余弦混合召回 Top20 → weighted / RRF / WRRF → 精排 Top5 → 阈值 0.75 → 兜底图。
          父图只看到 material_matching 节点和 material_matches，need 与召回候选留在子图。
        </Text>
      </Card>
      <Card
        size="small"
        title="人工确认"
        extra={
          <Button size="small" onClick={onOpenMaterials}>
            去素材库确认
          </Button>
        }
      >
        <Space wrap size={8}>
          <Tag color="green">
            已确认 {materialReview?.approved ?? 0}/{materialReview?.total ?? materials.length}
          </Tag>
          {materialReview?.rejected ? <Tag color="red">驳回 {materialReview.rejected}</Tag> : null}
          {materialReview?.pending ? <Tag color="gold">待确认 {materialReview.pending}</Tag> : null}
          <Text type="secondary">G3 需要全部 need 确认合格后才能通过；驳回与待确认都会阻断</Text>
        </Space>
      </Card>
      <Card
        title={`素材匹配（${materials.length}）`}
        extra={
          <Button size="small" onClick={onOpenMaterials}>
            在素材库打开
          </Button>
        }
      >
        {materials.length ? (
          <Table
            size="small"
            rowKey="need_id"
            pagination={false}
            dataSource={materials}
            columns={materialColumns}
          />
        ) : (
          <Empty description="还没有素材匹配结果" />
        )}
      </Card>
    </Space>
  );
}

interface ReviewTabProps {
  taskId: string;
  report: Record<string, any>;
  issues: ReviewIssue[];
}

export function ReviewTab({ taskId, report, issues }: ReviewTabProps) {
  const issueColumns: ColumnsType<ReviewIssue> = [
    {
      title: '级别',
      dataIndex: 'level',
      width: 90,
      render: (value: string) => <Tag color={value === 'ERROR' ? 'red' : 'orange'}>{value}</Tag>,
    },
    { title: '类型', dataIndex: 'issue_type', width: 110 },
    { title: '字段', dataIndex: 'target_field', width: 160 },
    { title: '问题', dataIndex: 'message' },
    {
      title: '命中规则',
      dataIndex: 'rule_id',
      width: 190,
      render: (value: string | null | undefined) =>
        value ? <span className="ops-mono">{value}</span> : <Text type="secondary">—</Text>,
    },
    { title: '建议', dataIndex: 'suggestion' },
  ];

  return (
    <Space direction="vertical" style={{ width: '100%' }} size="middle">
      <Card
        title="审核结论"
        extra={
          <Space>
            <Tag
              color={
                report.status === 'PASSED' ? 'green' : report.status === 'ERROR' ? 'red' : 'gold'
              }
            >
              {complianceStatusLabel(report.status)}
            </Tag>
            {report.stale ? <Tag color="orange">报告已过期</Tag> : null}
          </Space>
        }
      >
        <Text type="secondary">
          这是合规 / IP / 声明 / 语义的机器审核；人工内容审核在「概览与 Gate」的 G4。
        </Text>
        <Descriptions
          size="small"
          column={3}
          style={{ marginTop: 8 }}
          items={[
            { key: 'summary', label: '摘要', children: report.summary || '-' },
            { key: 'error', label: 'ERROR', children: report.error_count ?? '-' },
            { key: 'warning', label: 'WARNING', children: report.warning_count ?? '-' },
            { key: 'issues', label: '问题数', children: report.issue_count ?? issues.length },
            { key: 'round', label: '重写轮次', children: report.rewrite_rounds ?? '-' },
            { key: 'run', label: '审核 Run', children: report.review_run_id || '-' },
          ]}
        />
        <div style={{ marginTop: 8 }}>
          <Text type="secondary">改写字段：</Text>
          {(report.changed_fields || []).length ? (
            <Space wrap size={4}>
              {(report.changed_fields || []).map((field: string) => <Tag key={field}>{field}</Tag>)}
            </Space>
          ) : (
            <Text type="secondary">无</Text>
          )}
        </div>
      </Card>
      <Card
        size="small"
        title={
          report.status
            ? `本次审核规则（${report.rule_count ?? (report.rules || []).length} 条）`
            : '审核规则（尚未执行）'
        }
        extra={
          <Space wrap size={4}>
            {report.platform ? <Tag color="blue">{report.platform}</Tag> : null}
            {(report.rule_versions || []).map((version: number) => (
              <Tag key={version}>v{version}</Tag>
            ))}
            <Link to={`/rules?task=${taskId}`}>去规则库</Link>
          </Space>
        }
      >
        {(report.rules || []).length ? (
          <Table
            size="small"
            rowKey="id"
            pagination={false}
            dataSource={report.rules}
            columns={[
              {
                title: '规则 ID',
                dataIndex: 'id',
                width: 300,
                render: (value: string) => <span className="ops-mono">{value}</span>,
              },
              { title: '类型', dataIndex: 'type', width: 110 },
              { title: '要求值', dataIndex: 'value', width: 160 },
              {
                title: '版本',
                dataIndex: 'version',
                width: 70,
                render: (value: number) => `v${value}`,
              },
              {
                title: '本次结果',
                width: 110,
                render: (_: unknown, rule: any) => {
                  const result =
                    rule.result ||
                    ((report.hit_rule_ids || []).includes(rule.id) ? 'hit' : 'pass');
                  const meta: Record<string, { color: string; label: string }> = {
                    hit: { color: 'red', label: '命中' },
                    no_data: { color: 'gold', label: '待补' },
                    manual: { color: 'blue', label: '人工确认' },
                    pass: { color: 'green', label: '通过' },
                  };
                  const current = meta[result] || meta.pass;
                  return <Tag color={current.color}>{current.label}</Tag>;
                },
              },
            ]}
          />
        ) : (
          <Alert
            type={report.status ? 'warning' : 'info'}
            showIcon
            message={report.status ? '这份报告没有记录规则快照' : '还没有跑过机器审核'}
            description={
              report.status
                ? '旧版本产生的报告只存了问题计数；重新运行审核（或内容改动后再审）会写入本次使用的规则 ID 与版本。'
                : '规则会在「合规审核」节点随 Listing 生成后执行；现在可以先去规则库核对本平台的规则版本与要求值。'
            }
            action={<Link to={`/rules?task=${taskId}`}>查看平台规则库</Link>}
          />
        )}
        <Text type="secondary" style={{ fontSize: 11 }}>
          规则来自 compliance_rule 表；「命中」按 review_issue.rule_id 回溯。
          {report.rule_count
            ? `其中 ${report.enforced_rule_count ?? '—'} 条由程序自动校验${
                (report.no_data_rule_ids || []).length
                  ? `，${(report.no_data_rule_ids || []).length} 条缺主图数据待补`
                  : ''
              }，其余为类目资质/披露等需人工确认的条款。`
            : ''}
          规则之外还会跑参数一致性、声明证据、IP 与语义检查。
        </Text>
      </Card>
      <Card title="审核流程">
        <Steps
          size="small"
          current={report.status === 'PASSED' ? 6 : 4}
          items={[
            { title: '规则校验' },
            { title: 'IP 筛查' },
            { title: '声明证据' },
            { title: '语义复核' },
            { title: '局部重写' },
            { title: 'G4 内容审核' },
          ]}
        />
      </Card>
      <Card title={`审核问题（${issues.length}）`}>
        {issues.length ? (
          <Table
            size="small"
            rowKey="issue_id"
            pagination={false}
            dataSource={issues}
            columns={issueColumns}
          />
        ) : (
          <Alert type="success" showIcon message="没有审核问题：0 ERROR / 0 WARNING" />
        )}
      </Card>
    </Space>
  );
}

interface EvidenceTabProps {
  evidence: EvidenceItem[];
  events: RunEvent[];
}

export function EvidenceTab({ evidence, events }: EvidenceTabProps) {
  const evidenceColumns: ColumnsType<EvidenceItem> = [
    { title: 'evidence_id', dataIndex: 'id', width: 240 },
    { title: '类型', dataIndex: 'evidence_type', width: 150 },
    { title: '来源', dataIndex: 'source_url', width: 240 },
    { title: '原文', dataIndex: 'quote' },
  ];

  const eventColumns: ColumnsType<RunEvent> = [
    { title: '节点', dataIndex: 'node', width: 180 },
    { title: '事件', dataIndex: 'event_type', width: 180 },
    { title: '状态', dataIndex: 'status', width: 100 },
    { title: '耗时(ms)', dataIndex: 'duration_ms', width: 100 },
    { title: '摘要/错误', render: (_, record) => record.error || record.output_summary || '-' },
    { title: '时间', dataIndex: 'created_at', width: 180 },
  ];

  return (
    <Collapse
      defaultActiveKey={['evidence']}
      items={[
        {
          key: 'evidence',
          label: `证据索引（${evidence.length}）`,
          children: (
            <Table
              size="small"
              rowKey="id"
              pagination={{ pageSize: 10 }}
              dataSource={evidence}
              columns={evidenceColumns}
            />
          ),
        },
        {
          key: 'events',
          label: `运行事件（${events.length}）`,
          children: (
            <Table
              size="small"
              rowKey="id"
              pagination={{ pageSize: 10 }}
              dataSource={events}
              columns={eventColumns}
            />
          ),
        },
      ]}
    />
  );
}

interface PackageTabProps {
  text: string;
  format: 'json' | 'markdown';
  onLoad: (format: 'json' | 'markdown') => void;
  onDownload: () => void;
}

export function PackageTab({ text, format, onLoad, onDownload }: PackageTabProps) {
  return (
    <Space direction="vertical" style={{ width: '100%' }} size="middle">
      <Space wrap>
        <Button onClick={() => onLoad('json')}>加载 JSON</Button>
        <Button onClick={() => onLoad('markdown')}>加载 Markdown</Button>
        <Button icon={<DownloadOutlined />} onClick={onDownload} disabled={!text}>
          下载 {format.toUpperCase()}
        </Button>
      </Space>
      <pre className="package-pre">{text || '点击上方按钮加载内容包'}</pre>
    </Space>
  );
}
