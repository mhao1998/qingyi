/** 详情页「概览与 Gate」页签里的信息卡片，数据由详情的 state 响应透传。 */
import { useMemo } from 'react';
import { Alert, Button, Card, Col, Descriptions, Divider, Empty, Row, Space, Table, Tag, Typography } from 'antd';
import { complianceStatusLabel, taskStatusLabel } from '../../status';
import { GATE_NAMES } from '../../task-progress';
import type {
  ListingDraft,
  MaterialMatch,
  OpportunityCard,
  ProductBrief,
  RunEvent,
  Task,
} from '../../types';

const { Text } = Typography;

const AGENT_ROLES = [
  {
    agent: '选品洞察 Agent',
    nodes: ['selection_insight', 'product_brief'],
    skills: 'market_research / competitor_analysis / review_insight / product_strategy / ProductBrief',
  },
  {
    agent: 'Listing 创作 Agent',
    nodes: ['listing_creation'],
    skills: 'keyword_research / listing_creative / listing_lint / spec_consistency',
  },
  {
    agent: '素材匹配 Agent（RAG 子图）',
    nodes: ['material_matching', 'material_need_analysis', 'material_rerank', 'material_finalize'],
    skills: 'need 分析 / 混合召回 / 精排 / 兜底',
  },
  {
    agent: '合规审核 Agent',
    nodes: ['compliance_review'],
    skills: '规则 / IP / 声明证据 / 语义复核 / 局部重写',
  },
];

export function TaskSourceCard({ task, candidate }: { task?: Task; candidate?: any }) {
  const sourceLabel = candidate
    ? '选品采集'
    : task?.data_source === 'FIXTURE'
      ? '演示 fixtures'
      : '手工创建';
  return (
    <Card
      size="small"
      title="任务来源"
      extra={<Tag color={candidate ? 'blue' : task?.data_source === 'FIXTURE' ? 'purple' : 'default'}>{sourceLabel}</Tag>}
    >
      <Descriptions
        size="small"
        column={3}
        items={[
          {
            key: 'source',
            label: '来源',
            children: candidate?.source || task?.candidate_source || sourceLabel,
          },
          { key: 'candidate', label: '候选 ID', children: candidate?.id || task?.candidate_id || '—' },
          {
            key: 'platform',
            label: '平台 / 站点',
            children: `${task?.platform || '—'} / ${task?.site || '—'}`,
          },
          {
            key: 'title',
            label: '候选标题',
            children: candidate?.title || task?.candidate_title || task?.product_name || '—',
            span: 2,
          },
          { key: 'shop', label: '店铺', children: candidate?.shop || '—' },
          {
            key: 'price',
            label: '候选价格',
            children: candidate ? `${candidate.price ?? '—'} ${candidate.currency || ''}` : '—',
          },
          {
            key: 'created',
            label: '创建时间',
            children: String(task?.created_at || '').replace('T', ' ').slice(0, 19) || '—',
          },
          {
            key: 'link',
            label: '原始链接',
            children: candidate?.url ? (
              <a href={candidate.url} target="_blank" rel="noreferrer">
                打开候选页
              </a>
            ) : (
              '—'
            ),
          },
        ]}
      />
    </Card>
  );
}

export function ShopeeSnapshotCard({ market }: { market: Record<string, any> }) {
  return (
    <Card
      size="small"
      title="Shopee 市场快照（知虾 T+1）"
      extra={
        <Tag color="blue">
          {String(market.site || '').toUpperCase()} · {market.date || '—'}
        </Tag>
      }
    >
      <Descriptions
        size="small"
        column={4}
        items={(market.overview || []).map((row: any) => ({
          key: 'overview',
          label: '站点 30 天销量 / GMV',
          children: `${Number(row.sales30day || 0).toLocaleString('en-US')} 件 / ฿${Number(
            row.gmv30day || 0,
          ).toLocaleString('en-US', { maximumFractionDigits: 0 })}`,
        }))}
      />
      <Table
        size="small"
        rowKey="category_id"
        pagination={false}
        style={{ marginTop: 8 }}
        dataSource={market.top_categories || []}
        columns={[
          {
            title: '一级类目',
            dataIndex: 'category_name_cn',
            render: (value: string, record: any) => value || record.category_name || record.category_id,
          },
          {
            title: '30 天销量',
            dataIndex: 'sales30day',
            width: 130,
            render: (value: number) => Number(value || 0).toLocaleString('en-US'),
          },
          {
            title: '30 天 GMV',
            dataIndex: 'gmv30day',
            width: 150,
            render: (value: number) =>
              `฿${Number(value || 0).toLocaleString('en-US', { maximumFractionDigits: 0 })}`,
          },
          {
            title: '商品数',
            dataIndex: 'item_count',
            width: 110,
            render: (value: number) => Number(value || 0).toLocaleString('en-US'),
          },
        ]}
      />
    </Card>
  );
}

interface AgentTablesProps {
  events: RunEvent[];
  taskStatus?: string;
  candidates: OpportunityCard[];
  brief?: ProductBrief;
  draft?: ListingDraft;
  report: Record<string, any>;
  materialMatches: MaterialMatch[];
  materialTaskId?: string;
}

export function AgentTables({
  events,
  taskStatus,
  candidates,
  brief,
  draft,
  report,
  materialMatches,
  materialTaskId,
}: AgentTablesProps) {
  const agentRows = useMemo(
    () =>
      AGENT_ROLES.map((role) => {
        const roleEvents = events
          .filter((event) => role.nodes.includes(event.node))
          .slice()
          .sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)));
        const latest = roleEvents[0];
        let status = '未运行';
        if (latest?.event_type === 'NODE_COMPLETED') status = '完成';
        else if (latest?.event_type === 'NODE_STARTED') status = '运行中';
        else if (latest?.event_type?.includes('GATE')) status = '等待确认';
        else if (latest) status = latest.status || '—';
        else if (role.nodes.includes('finalize') && taskStatus === 'COMPLETED') status = '完成';
        return {
          ...role,
          nodesLabel: role.nodes.join(' / '),
          status,
          summary: String(latest?.output_summary || latest?.error || '—').slice(0, 140),
        };
      }),
    [events, taskStatus],
  );

  const agentDecisionRows = useMemo(() => {
    const selected = candidates[0];
    return [
      {
        agent: '选品洞察 Agent',
        decision: selected
          ? `${candidates.length} 个机会，推荐 ${selected.recommended_action}：${selected.product_name}`
          : '尚未产出机会卡',
        basis: brief
          ? `综合分 ${selected?.score?.overall ?? '—'} · 目标价 ${brief.target_price} · 目标毛利 ${(Number(brief.target_margin) * 100).toFixed(1)}% · MOQ ${brief.moq}`
          : selected
            ? `综合分 ${selected.score?.overall ?? '—'} · 价格带 ${selected.price_band}`
            : '—',
        human: 'G1 选题确认 / G2 方案确认',
      },
      {
        agent: 'Listing 创作 Agent',
        decision: draft
          ? `标题 ${draft.title.length} 字符 · ${draft.bullet_points.length} 条五点 · Lint ${(draft.lint_issues || []).length} 个问题`
          : '尚未生成 Listing',
        basis: draft ? `关键词覆盖：${draft.search_terms ? '已生成' : '—'} · 证据由合规 Agent 复核` : '—',
        human: 'G4 内容审核',
      },
      {
        agent: '素材匹配 Agent（RAG 子图）',
        decision: materialMatches.length
          ? `${materialMatches.length} 个素材匹配 · 任务 ${materialTaskId || '—'}`
          : '尚未匹配素材',
        basis: 'need 分析 → 混合召回 → 精排 → 兜底',
        human: 'G3 素材任务',
      },
      {
        agent: '合规审核 Agent',
        decision: report.status ? `审核结论：${complianceStatusLabel(report.status)}` : '尚未审核',
        basis: `ERROR ${report.error_count ?? '—'} · WARNING ${report.warning_count ?? '—'} · 重写 ${report.rewrite_rounds ?? '—'} 轮`,
        human: 'G4 内容审核',
      },
    ];
  }, [candidates, brief, draft, report, materialMatches, materialTaskId]);

  const uniqueNodes = useMemo(() => Array.from(new Set(events.map((event) => event.node))), [events]);

  return (
    <Space direction="vertical" style={{ width: '100%' }} size="middle">
      <Card
        size="small"
        title="Agent 决策（人工只看结果）"
        extra={<Tag color="green">自动产出</Tag>}
      >
        <Alert
          type="success"
          showIcon
          style={{ marginBottom: 8 }}
          message="价格、成本、关键词、卖点、规格都由 Agent 产出；人工只在 G1-G4 点击确认/驳回。"
          description="当前 Agent 是规则 + 技能编排，不是自由对话；决策依据来自机会卡、ProductBrief、Listing、素材和合规报告。"
        />
        <Table
          size="small"
          rowKey="agent"
          pagination={false}
          dataSource={agentDecisionRows}
          scroll={{ x: 980 }}
          columns={[
            { title: 'Agent', dataIndex: 'agent', width: 200 },
            { title: 'Agent 自主判断', dataIndex: 'decision', width: 360 },
            { title: '依据', dataIndex: 'basis' },
            { title: '人工动作', dataIndex: 'human', width: 150, render: (value: string) => <Tag color="gold">{value}</Tag> },
          ]}
        />
      </Card>
      <Card
        size="small"
        title="Agent 协作（本任务）"
        extra={<Text type="secondary">LangGraph 节点 → Agent</Text>}
      >
        <Table
          size="small"
          rowKey="agent"
          pagination={false}
          dataSource={agentRows}
          scroll={{ x: 860 }}
          columns={[
            { title: 'Agent', dataIndex: 'agent', width: 180 },
            { title: '节点', dataIndex: 'nodesLabel', width: 230 },
            { title: '技能', dataIndex: 'skills' },
            {
              title: '状态',
              dataIndex: 'status',
              width: 100,
              render: (value: string) => (
                <Tag color={value === '完成' ? 'green' : value === '运行中' ? 'processing' : value === '等待确认' ? 'gold' : 'default'}>
                  {value}
                </Tag>
              ),
            },
            { title: '最近事件', dataIndex: 'summary', ellipsis: true },
          ]}
        />
        <div style={{ marginTop: 8 }}>
          <Text type="secondary">实际执行节点（{uniqueNodes.length}）：</Text>
          <Space wrap size={4} style={{ marginTop: 4 }}>
            {uniqueNodes.map((node) => <Tag key={node}>{node}</Tag>)}
          </Space>
        </div>
      </Card>
    </Space>
  );
}

interface CheckpointCardProps {
  taskId: string;
  gate?: string;
  status?: string;
  resumeCount: number;
  gateEvents: RunEvent[];
  nextNodes?: string[];
}

export function CheckpointCard({
  taskId,
  gate,
  status,
  resumeCount,
  gateEvents,
  nextNodes,
}: CheckpointCardProps) {
  return (
    <Card
      size="small"
      title="中断与恢复（Checkpoint）"
      extra={<Text type="secondary">LangGraph interrupt + SQLite</Text>}
    >
      <Descriptions
        size="small"
        column={3}
        items={[
          { key: 'thread', label: '线程 ID', children: taskId },
          {
            key: 'gate',
            label: '当前 Gate',
            children: gate ? `${gate} ${GATE_NAMES[gate] || ''}`.trim() : '—',
          },
          { key: 'resume', label: '已恢复次数', children: resumeCount },
          { key: 'status', label: '任务状态', children: taskStatusLabel(status) },
          { key: 'store', label: 'Checkpoint', children: 'SqliteSaver（重启可恢复）' },
          { key: 'next', label: '下一个节点', children: nextNodes?.join(', ') || '—' },
        ]}
      />
      {gateEvents.length ? (
        <Table
          size="small"
          rowKey="id"
          pagination={false}
          style={{ marginTop: 8 }}
          dataSource={gateEvents}
          columns={[
            { title: '时间', dataIndex: 'created_at', width: 180 },
            {
              title: 'Gate',
              dataIndex: 'node',
              width: 90,
              render: (value: string) => String(value || '').replace('gate_', '').toUpperCase(),
            },
            {
              title: '事件',
              dataIndex: 'event_type',
              width: 190,
              render: (value: string) =>
                ({
                  GATE_WAITING: '挂起等待人工',
                  GATE_RESUME_REQUESTED: '提交恢复请求',
                  GATE_RESUMED: '从 Checkpoint 恢复',
                })[value] || value,
            },
            { title: '操作 / 原因', render: (_, record) => record.output_summary || record.error || '—' },
          ]}
        />
      ) : (
        <Text type="secondary">本任务还没有发生 Gate 中断。</Text>
      )}
    </Card>
  );
}

export function SupplierComparisonCard({
  comparison,
  canSwitch,
  onSwitch,
}: {
  comparison?: {
    quotes?: Array<Record<string, any>>;
    recommended_supplier_id?: string;
    reason?: string;
  };
  canSwitch?: boolean;
  onSwitch?: (supplierId: string) => void;
}) {
  const quotes = comparison?.quotes || [];
  const recommended = comparison?.recommended_supplier_id;
  const recommendedName = quotes.find((quote) => quote.supplier_id === recommended)?.name;
  if (!quotes.length) return null;
  return (
    <Card
      size="small"
      title="供应商比价"
      extra={<Tag color="green">推荐 {recommendedName || recommended || '—'}</Tag>}
    >
      <Table
        size="small"
        rowKey="supplier_id"
        pagination={false}
        dataSource={quotes}
        columns={[
          {
            title: '供应商',
            dataIndex: 'name',
            render: (value: string, record: any) => (
              <Space size={4}>
                <Text strong={record.supplier_id === recommended}>{value}</Text>
                {record.supplier_id === recommended ? <Tag color="green">采用</Tag> : null}
                {!record.verified ? <Tag color="gold">未验证</Tag> : null}
              </Space>
            ),
          },
          {
            title: '报价',
            dataIndex: 'price',
            width: 110,
            render: (value: number, record: any) => `${value} ${record.currency || ''}`,
          },
          { title: '运费', dataIndex: 'shipping_cost', width: 90 },
          { title: 'MOQ', dataIndex: 'moq', width: 80 },
          { title: '交期(天)', dataIndex: 'lead_time_days', width: 90 },
          { title: '信任分', dataIndex: 'trust_score', width: 80 },
          {
            title: '报价+运费',
            width: 110,
            render: (_, record: any) =>
              Number(record.price || 0) + Number(record.shipping_cost || 0),
          },
          ...(canSwitch && onSwitch
            ? [
                {
                  title: '操作',
                  width: 90,
                  render: (_: unknown, record: any) =>
                    record.supplier_id === recommended ? (
                      <Tag color="green">已采用</Tag>
                    ) : (
                      <Button size="small" onClick={() => onSwitch(record.supplier_id)}>
                        采用
                      </Button>
                    ),
                },
              ]
            : []),
        ]}
      />
      {comparison?.reason ? (
        <div style={{ marginTop: 8 }}>
          <Text type="secondary">推荐理由：{comparison.reason}</Text>
        </div>
      ) : null}
    </Card>
  );
}

export function BriefHistoryCard({
  history,
  canRollback,
  onRollback,
}: {
  history: Array<Record<string, any>>;
  canRollback?: boolean;
  onRollback?: (record: Record<string, any>) => void;
}) {
  if (!history.length) return null;
  return (
    <Card
      size="small"
      title={`方案版本（${history.length}）`}
      extra={<Text type="secondary">每次编辑保留 before/after 快照</Text>}
    >
      <Table
        size="small"
        rowKey="id"
        pagination={false}
        dataSource={history}
        columns={[
          { title: '版本', dataIndex: 'version', width: 70, render: (value: number) => `v${value}` },
          {
            title: '时间',
            dataIndex: 'created_at',
            width: 180,
            render: (value: string) => String(value || '').replace('T', ' ').slice(0, 19),
          },
          { title: '操作人', dataIndex: 'operator', width: 120 },
          {
            title: '变更字段',
            dataIndex: 'changed_fields',
            render: (value: string[]) => (
              <Space wrap size={4}>
                {(value || []).map((field) => (
                  <Tag key={field}>{field}</Tag>
                ))}
              </Space>
            ),
          },
          { title: '原因', dataIndex: 'reason', render: (value: string) => value || '—' },
          ...(canRollback && onRollback
            ? [
                {
                  title: '操作',
                  width: 110,
                  render: (_: unknown, record: Record<string, any>) => (
                    <Button size="small" onClick={() => onRollback(record)}>
                      回填此版本
                    </Button>
                  ),
                },
              ]
            : []),
        ]}
      />
    </Card>
  );
}

export function OpportunityCards({
  candidates,
  brief,
}: {
  candidates: OpportunityCard[];
  brief?: ProductBrief;
}) {
  return (
    <>
      <Card title="机会卡">
        {candidates.length === 0 ? (
          <Empty description="还没有选品结果，先运行任务" />
        ) : (
          <Row gutter={[12, 12]}>
            {candidates.map((item) => (
              <Col xs={24} md={8} key={item.opportunity_id}>
                <Card
                  size="small"
                  title={item.product_name}
                  extra={<Tag color={item.recommended_action === 'GO' ? 'green' : 'gold'}>{item.recommended_action}</Tag>}
                >
                  <Descriptions
                    size="small"
                    column={1}
                    items={[
                      { key: 'overall', label: '综合分', children: item.score?.overall },
                      { key: 'price', label: '价格带', children: item.price_band },
                      { key: 'margin', label: '预估净利率', children: item.estimated_margin },
                      { key: 'evidence', label: '证据数', children: item.evidence_ids?.length || 0 },
                    ]}
                  />
                  <Divider style={{ margin: '8px 0' }} />
                  <Space wrap>
                    {item.risks?.map((risk) => <Tag key={risk}>{risk}</Tag>)}
                  </Space>
                </Card>
              </Col>
            ))}
          </Row>
        )}
      </Card>
      {brief && (
        <Card title="ProductBrief">
          <Descriptions
            size="small"
            column={2}
            items={[
              { key: 'name', label: '产品', children: brief.product_name },
              { key: 'user', label: '目标用户', children: brief.target_user },
              { key: 'core', label: '主卖点', children: brief.core_selling_point, span: 2 },
              {
                key: 'secondary',
                label: '副卖点',
                children: brief.secondary_points?.join(' / ') || '—',
                span: 2,
              },
              { key: 'price', label: '目标价', children: brief.target_price },
              { key: 'margin', label: '目标毛利', children: brief.target_margin },
              { key: 'moq', label: 'MOQ', children: brief.moq },
              { key: 'lead', label: '交期', children: `${brief.lead_time_days} 天` },
              { key: 'evidence', label: '证据数', children: brief.evidence_ids?.length || 0 },
            ]}
          />
          {brief.selling_point_basis?.length ? (
            <div style={{ marginTop: 8 }}>
              <Text type="secondary">卖点依据（自动生成）</Text>
              <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>
                {brief.selling_point_basis.map((line) => (
                  <li key={line}>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      {line}
                    </Text>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </Card>
      )}
    </>
  );
}
