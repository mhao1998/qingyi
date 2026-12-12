/**
 * 任务进度相关的纯函数与文案映射。
 *
 * 不依赖 React，也不依赖组件状态，可以直接用 vitest 覆盖；
 * 各页面（任务列表、任务详情、顶部商品条）都从这里取，避免各写一份。
 */

import type { Task } from './types';

export type ProductStage = 'candidate' | 'qualified' | 'task' | 'content' | 'listing' | 'review';

export const STAGE_LABEL: Record<ProductStage, string> = {
  candidate: '候选',
  qualified: '已判定',
  task: '任务中',
  content: '内容中',
  listing: '上架中',
  review: '复盘中',
};

export const GATE_NAMES: Record<string, string> = {
  G1: '选题确认',
  G2: '方案确认',
  G3: '素材任务',
  G4: '内容审核',
};

export const gateLabel = (code?: string | null) => (code ? GATE_NAMES[code] || code : '—');

/** 节点名（gate_g1）→ 「G1 选题确认」，用于一行内的短提示。 */
export function gateShort(node?: string | null): string {
  const code = String(node || '').replace('gate_', '').toUpperCase();
  if (!code) return '—';
  return GATE_NAMES[code] ? `${code} ${GATE_NAMES[code]}` : code;
}

/** 任务当前节点 → Gate 序号（0-4）。 */
export function gateNumber(task: Task): number {
  if (task.status === 'COMPLETED') return 4;
  if (task.status === 'CANCELLED') return 0;
  const gateMatch = /^gate_g([1-4])$/.exec(task.current_node || '');
  if (gateMatch) return Number(gateMatch[1]);
  const byNode: Record<string, number> = {
    selection_insight: 0,
    product_brief: 1,
    listing_creation: 2,
    material_matching: 3,
    compliance_review: 3,
    finalize: 4,
  };
  return byNode[task.current_node] ?? 0;
}

/** 任务当前节点 → 「n/4 · 阶段名」，用于列表的进度列。 */
export function gateProgress(task: Task): string {
  if (task.status === 'COMPLETED') return '4/4 · 已完成';
  if (task.status === 'REVIEW_STALE') return '4/4 · 待复审';
  if (task.status === 'CANCELLED') return '—';
  const gateMatch = /^gate_g([1-4])$/.exec(task.current_node || '');
  if (gateMatch) return `${gateMatch[1]}/4 · ${GATE_NAMES[`G${gateMatch[1]}`]}`;
  const byNode: Record<string, string> = {
    selection_insight: '0/4 · 选品洞察',
    product_brief: '1/4 · 产品方案',
    listing_creation: '2/4 · Listing 创作',
    material_matching: '3/4 · 素材匹配',
    compliance_review: '3/4 · 合规审核',
    finalize: '4/4 · 完成',
  };
  return byNode[task.current_node] || (task.status === 'CREATED' ? '0/4 · 未开始' : '—');
}

/** 任务此刻在谁手里（Agent 名 / 等待人工 / 已完成）。 */
export function currentAgent(task: Task): string {
  if (task.status === 'CANCELLED') return '—';
  if (task.status === 'REVIEW_STALE') return '审核已过期';
  if (task.status === 'COMPLETED') return '已完成';
  const node = task.current_node || '';
  if (node === 'CREATED' || task.status === 'CREATED') return '待启动';
  if (node.startsWith('gate_')) return '等待人工';
  if (node === 'selection_insight' || node === 'product_brief') return '选品洞察';
  if (node === 'listing_creation') return 'Listing 创作';
  if (node.startsWith('material_')) return '素材匹配（RAG）';
  if (node === 'compliance_review') return '合规审核';
  if (node === 'finalize') return '系统';
  return node || '—';
}

/** 任务 → 商品阶段的当前阶段（顶部阶段流的来源）。 */
export function stageOfTask(task: Task): ProductStage {
  if (task.status === 'COMPLETED') {
    return 'review';
  }
  if (task.status === 'REVIEW_STALE') {
    return 'content';
  }
  const node = task.current_node || '';
  if (node === 'listing_creation') {
    return 'content';
  }
  if (
    ['material_matching', 'gate_g3', 'compliance_review', 'gate_g4', 'finalize'].includes(node)
  ) {
    return 'listing';
  }
  return 'task';
}
