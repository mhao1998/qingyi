/** Agent 轨迹：把 run_event 按节点归组，映射到负责的 Agent，供详情页时间线展示。 */
import type { RunEvent } from './types';

export const AGENT_BY_NODE: Record<string, string> = {
  selection_insight: '选品洞察 Agent',
  product_brief: '选品洞察 Agent',
  listing_creation: 'Listing 创作 Agent',
  material_matching: '素材匹配 Agent',
  material_need_analysis: '素材匹配 Agent',
  material_retrieval: '素材匹配 Agent',
  material_rerank: '素材匹配 Agent',
  material_finalize: '素材匹配 Agent',
  material_review: '素材匹配 Agent',
  compliance_review: '合规审核 Agent',
  finalize: '系统',
  graph: '编排器',
};

export const SKILLS_BY_NODE: Record<string, string> = {
  selection_insight: 'market_research / competitor_analysis / review_insight',
  product_brief: 'product_strategy / selling_points',
  listing_creation: 'keyword_research / listing_creative / listing_lint · 工具 lint_listing / keyword_coverage / apply_rewrite',
  material_matching: '素材 RAG 子图',
  material_need_analysis: 'need 分析',
  material_retrieval: 'search_materials（带重试）',
  material_rerank: '混合召回 / 精排 / 阈值 / 兜底',
  material_finalize: '素材任务',
  compliance_review: '规则 / IP / 声明 / 语义 / 重写 · 工具 list_open_issues / escalate_to_manual',
  finalize: '内容包 / 上架包',
  graph: 'LangGraph 编排',
};

/** 节点 → 使用的技能；未知节点返回空串，不假装有技能。 */
export function skillsForNode(node: string): string {
  return SKILLS_BY_NODE[node] || '';
}

export interface TraceGroup {
  node: string;
  agent: string;
  skills: string;
  events: RunEvent[];
  startedAt: string;
  durationMs: number | null;
  status: string;
}

/** 节点 → Agent 名称；Gate 节点与未知节点单独归类，避免硬编成某个 Agent。 */
export function agentForNode(node: string): string {
  if (AGENT_BY_NODE[node]) return AGENT_BY_NODE[node];
  if (node.startsWith('gate_')) return '人工 Gate';
  return node || '—';
}

function groupStatus(events: RunEvent[]): string {
  if (events.some((event) => event.event_type === 'NODE_FAILED')) return '失败';
  if (events.some((event) => event.event_type === 'NODE_STARTED') && !events.some((event) => event.event_type === 'NODE_COMPLETED')) {
    return '进行中';
  }
  if (events.some((event) => event.event_type === 'GATE_WAITING')) return '等待人工';
  if (events.some((event) => event.event_type === 'GATE_RESUMED')) return '已恢复';
  if (events.some((event) => event.event_type === 'NODE_COMPLETED')) return '完成';
  return events[events.length - 1]?.status || '—';
}

/** 事件 → 按节点分组的时间线，节点内按时间升序，节点间按首次出现排序。 */
export function buildTrace(events: RunEvent[]): TraceGroup[] {
  const order: string[] = [];
  const buckets = new Map<string, RunEvent[]>();
  for (const event of events) {
    const node = event.node || 'unknown';
    if (!buckets.has(node)) {
      buckets.set(node, []);
      order.push(node);
    }
    buckets.get(node)!.push(event);
  }
  return order.map((node) => {
    const rows = (buckets.get(node) || [])
      .slice()
      .sort((a, b) => String(a.created_at).localeCompare(String(b.created_at)));
    const durations = rows
      .map((row) => Number(row.duration_ms || 0))
      .filter((value) => value > 0);
    return {
      node,
      agent: agentForNode(node),
      skills: skillsForNode(node),
      events: rows,
      startedAt: rows[0]?.created_at || '',
      durationMs: durations.length ? durations.reduce((sum, value) => sum + value, 0) : null,
      status: groupStatus(rows),
    };
  });
}

export interface TraceAgentStat {
  agent: string;
  nodes: number;
  events: number;
  failed: number;
}

/** 按 Agent 聚合：几个节点、多少事件、多少失败，用于轨迹页顶部概览。 */
export function traceAgentStats(events: RunEvent[]): TraceAgentStat[] {
  const nodesByAgent = new Map<string, Set<string>>();
  const stats = new Map<string, TraceAgentStat>();
  for (const event of events) {
    const node = event.node || 'unknown';
    const agent = agentForNode(node);
    const row = stats.get(agent) || { agent, nodes: 0, events: 0, failed: 0 };
    const nodes = nodesByAgent.get(agent) || new Set<string>();
    nodes.add(node);
    nodesByAgent.set(agent, nodes);
    row.nodes = nodes.size;
    row.events += 1;
    if (event.event_type === 'NODE_FAILED' || event.status === 'FAILED') row.failed += 1;
    stats.set(agent, row);
  }
  return Array.from(stats.values()).sort((a, b) => b.events - a.events);
}
