/** Agent 轨迹：把 run_event 按节点归组，映射到负责的 Agent，供详情页时间线展示。 */
import type { RunEvent } from './types';

export const AGENT_BY_NODE: Record<string, string> = {
  selection_insight: '选品洞察 Agent',
  product_brief: '选品洞察 Agent',
  listing_creation: 'Listing 创作 Agent',
  material_matching: '素材匹配 Agent',
  material_need_analysis: '素材匹配 Agent',
  material_rerank: '素材匹配 Agent',
  material_finalize: '素材匹配 Agent',
  compliance_review: '合规审核 Agent',
  finalize: '系统',
  graph: '编排器',
};

export interface TraceGroup {
  node: string;
  agent: string;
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
      events: rows,
      startedAt: rows[0]?.created_at || '',
      durationMs: durations.length ? durations.reduce((sum, value) => sum + value, 0) : null,
      status: groupStatus(rows),
    };
  });
}
