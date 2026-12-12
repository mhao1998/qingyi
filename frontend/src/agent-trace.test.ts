import { describe, expect, it } from 'vitest';
import { agentForNode, buildTrace, skillsForNode, traceAgentStats } from './agent-trace';
import type { RunEvent } from './types';

const event = (
  node: string,
  event_type: string,
  created_at: string,
  extra: Partial<RunEvent> = {},
) =>
  ({
    id: Number(created_at.replace(/\D/g, '')),
    node,
    event_type,
    created_at,
    status: 'RUNNING',
    duration_ms: null,
    output_summary: null,
    error: null,
    ...extra,
  }) as RunEvent;

describe('agentForNode', () => {
  it('已知节点映射到 Agent', () => {
    expect(agentForNode('selection_insight')).toBe('选品洞察 Agent');
    expect(agentForNode('material_rerank')).toBe('素材匹配 Agent');
    expect(agentForNode('material_retrieval')).toBe('素材匹配 Agent');
    expect(agentForNode('compliance_review')).toBe('合规审核 Agent');
  });

  it('Gate 与未知节点不硬编成 Agent', () => {
    expect(agentForNode('gate_g2')).toBe('人工 Gate');
    expect(agentForNode('custom_node')).toBe('custom_node');
    expect(agentForNode('')).toBe('—');
  });
});

describe('skillsForNode', () => {
  it('已知节点带技能，未知节点为空', () => {
    expect(skillsForNode('listing_creation')).toContain('listing_creative');
    expect(skillsForNode('listing_creation')).toContain('apply_rewrite');
    expect(skillsForNode('material_retrieval')).toContain('重试');
    expect(skillsForNode('compliance_review')).toContain('escalate_to_manual');
    expect(skillsForNode('custom_node')).toBe('');
  });
});

describe('traceAgentStats', () => {
  it('按 Agent 聚合节点与事件数', () => {
    const stats = traceAgentStats([
      event('selection_insight', 'NODE_STARTED', '2026-12-12T10:00:00'),
      event('product_brief', 'NODE_COMPLETED', '2026-12-12T10:00:01'),
      event('listing_creation', 'NODE_STARTED', '2026-12-12T10:00:02'),
      event('gate_g1', 'GATE_WAITING', '2026-12-12T10:00:03'),
    ]);
    const selection = stats.find((row) => row.agent === '选品洞察 Agent');
    expect(selection).toMatchObject({ nodes: 2, events: 2, failed: 0 });
    expect(stats.find((row) => row.agent === '人工 Gate')?.events).toBe(1);
  });

  it('失败事件计入 failed 且该 Agent 排前面', () => {
    const stats = traceAgentStats([
      event('listing_creation', 'NODE_FAILED', '2026-12-12T10:00:00'),
      event('listing_creation', 'TOOL_CALL', '2026-12-12T10:00:01'),
      event('finalize', 'NODE_COMPLETED', '2026-12-12T10:00:02'),
    ]);
    expect(stats[0].agent).toBe('Listing 创作 Agent');
    expect(stats[0]).toMatchObject({ nodes: 1, events: 2, failed: 1 });
  });
});

describe('buildTrace', () => {
  it('按节点分组并按时间升序', () => {
    const trace = buildTrace([
      event('listing_creation', 'NODE_STARTED', '2026-12-12T10:00:02'),
      event('selection_insight', 'NODE_STARTED', '2026-12-12T10:00:00'),
      event('selection_insight', 'NODE_COMPLETED', '2026-12-12T10:00:01'),
    ]);
    expect(trace.map((group) => group.node)).toEqual(['listing_creation', 'selection_insight']);
    expect(trace[1].events[0].event_type).toBe('NODE_STARTED');
    expect(trace[1].status).toBe('完成');
  });

  it('失败优先于完成', () => {
    const trace = buildTrace([
      event('listing_creation', 'NODE_STARTED', '2026-12-12T10:00:00'),
      event('listing_creation', 'NODE_FAILED', '2026-12-12T10:00:01', { error: 'boom' }),
    ]);
    expect(trace[0].status).toBe('失败');
  });

  it('Gate 节点归到人工 Gate 并识别等待', () => {
    const trace = buildTrace([event('gate_g2', 'GATE_WAITING', '2026-12-12T10:00:00')]);
    expect(trace[0].agent).toBe('人工 Gate');
    expect(trace[0].status).toBe('等待人工');
  });

  it('累计耗时只算正数', () => {
    const trace = buildTrace([
      event('product_brief', 'NODE_STARTED', '2026-12-12T10:00:00', { duration_ms: 100 }),
      event('product_brief', 'NODE_COMPLETED', '2026-12-12T10:00:01', { duration_ms: 250 }),
    ]);
    expect(trace[0].durationMs).toBe(350);
  });
});
