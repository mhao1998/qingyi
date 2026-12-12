import { describe, expect, it } from 'vitest';
import { complianceStatusLabel, taskStatusColor, taskStatusLabel } from './status';
import { currentAgent, gateLabel, gateNumber, gateProgress, gateShort, stageOfTask } from './task-progress';
import type { Task } from './types';

/** 这些函数只读 status / current_node，其余字段无用。 */
const task = (status: string, current_node = '') =>
  ({ id: 'task_test', status, current_node }) as unknown as Task;

describe('gateProgress', () => {
  it('已完成的终态优先于节点', () => {
    expect(gateProgress(task('COMPLETED', 'finalize'))).toBe('4/4 · 已完成');
    expect(gateProgress(task('REVIEW_STALE', 'compliance_review'))).toBe('4/4 · 待复审');
    expect(gateProgress(task('CANCELLED'))).toBe('—');
  });

  it('停在 Gate 时显示序号与阶段名', () => {
    expect(gateProgress(task('WAITING_GATE', 'gate_g2'))).toBe('2/4 · 方案确认');
    expect(gateProgress(task('WAITING_GATE', 'gate_g4'))).toBe('4/4 · 内容审核');
  });

  it('非 Gate 节点按节点映射', () => {
    expect(gateProgress(task('RUNNING', 'listing_creation'))).toBe('2/4 · Listing 创作');
    expect(gateProgress(task('RUNNING', 'material_matching'))).toBe('3/4 · 素材匹配');
    expect(gateProgress(task('RUNNING', 'finalize'))).toBe('4/4 · 完成');
  });

  it('未知节点回到 CREATED 兜底', () => {
    expect(gateProgress(task('CREATED'))).toBe('0/4 · 未开始');
    expect(gateProgress(task('RUNNING', 'unknown_node'))).toBe('—');
  });
});

describe('gateNumber', () => {
  it('终态分别为 4 与 0', () => {
    expect(gateNumber(task('COMPLETED'))).toBe(4);
    expect(gateNumber(task('CANCELLED'))).toBe(0);
  });

  it('Gate 与节点都能算序号', () => {
    expect(gateNumber(task('WAITING_GATE', 'gate_g3'))).toBe(3);
    expect(gateNumber(task('RUNNING', 'product_brief'))).toBe(1);
    expect(gateNumber(task('RUNNING', 'material_matching'))).toBe(3);
    expect(gateNumber(task('RUNNING', 'finalize'))).toBe(4);
  });

  it('未知节点视为 0', () => {
    expect(gateNumber(task('RUNNING', 'nope'))).toBe(0);
  });
});

describe('currentAgent', () => {
  it('终态与过期优先', () => {
    expect(currentAgent(task('CANCELLED', 'gate_g1'))).toBe('—');
    expect(currentAgent(task('REVIEW_STALE', 'compliance_review'))).toBe('审核已过期');
    expect(currentAgent(task('COMPLETED', 'finalize'))).toBe('已完成');
  });

  it('各类节点映射到负责方', () => {
    expect(currentAgent(task('WAITING_GATE', 'gate_g1'))).toBe('等待人工');
    expect(currentAgent(task('RUNNING', 'selection_insight'))).toBe('选品洞察');
    expect(currentAgent(task('RUNNING', 'listing_creation'))).toBe('Listing 创作');
    expect(currentAgent(task('RUNNING', 'material_matching'))).toBe('素材匹配（RAG）');
    expect(currentAgent(task('RUNNING', 'compliance_review'))).toBe('合规审核');
    expect(currentAgent(task('RUNNING', 'finalize'))).toBe('系统');
  });

  it('未知节点原样回显，空节点返回占位', () => {
    expect(currentAgent(task('RUNNING', 'custom_node'))).toBe('custom_node');
    expect(currentAgent(task('RUNNING'))).toBe('—');
  });

  it('未启动的任务不暴露 CREATED 枚举', () => {
    expect(currentAgent(task('CREATED', 'CREATED'))).toBe('待启动');
    expect(currentAgent(task('CREATED'))).toBe('待启动');
  });
});

describe('stageOfTask', () => {
  it('完成进复盘，过期回到内容中', () => {
    expect(stageOfTask(task('COMPLETED'))).toBe('review');
    expect(stageOfTask(task('REVIEW_STALE'))).toBe('content');
  });

  it('内容与上架阶段按节点划分', () => {
    expect(stageOfTask(task('RUNNING', 'listing_creation'))).toBe('content');
    expect(stageOfTask(task('RUNNING', 'material_matching'))).toBe('listing');
    expect(stageOfTask(task('WAITING_GATE', 'gate_g3'))).toBe('listing');
    expect(stageOfTask(task('RUNNING', 'compliance_review'))).toBe('listing');
    expect(stageOfTask(task('WAITING_GATE', 'gate_g4'))).toBe('listing');
  });

  it('早期节点仍在任务中', () => {
    expect(stageOfTask(task('WAITING_GATE', 'gate_g1'))).toBe('task');
    expect(stageOfTask(task('RUNNING', 'product_brief'))).toBe('task');
  });
});

describe('gateLabel', () => {
  it('已知 Gate 出中文，未知原样返回', () => {
    expect(gateLabel('G1')).toBe('选题确认');
    expect(gateLabel('G9')).toBe('G9');
    expect(gateLabel(null)).toBe('—');
    expect(gateLabel(undefined)).toBe('—');
  });
});

describe('gateShort', () => {
  it('节点名转成「序号 + 中文」', () => {
    expect(gateShort('gate_g1')).toBe('G1 选题确认');
    expect(gateShort('gate_g4')).toBe('G4 内容审核');
  });

  it('未知或空节点不编造文案', () => {
    expect(gateShort('gate_g9')).toBe('G9');
    expect(gateShort('')).toBe('—');
    expect(gateShort(undefined)).toBe('—');
  });
});

describe('status 文案与颜色', () => {
  it('任务状态有中文映射，未知枚举原样暴露', () => {
    expect(taskStatusLabel('COMPLETED')).toBe('已完成');
    expect(taskStatusLabel('REVIEW_STALE')).toBe('审核已过期');
    expect(taskStatusLabel('FUTURE_STATUS')).toBe('FUTURE_STATUS');
    expect(taskStatusLabel(undefined)).toBe('—');
  });

  it('任务状态颜色缺省为 default', () => {
    expect(taskStatusColor('FAILED')).toBe('red');
    expect(taskStatusColor('WAITING_GATE')).toBe('gold');
    expect(taskStatusColor('FUTURE_STATUS')).toBe('default');
  });

  it('合规状态缺省为未运行', () => {
    expect(complianceStatusLabel('PASSED')).toBe('通过');
    expect(complianceStatusLabel('ERROR')).toBe('不通过');
    expect(complianceStatusLabel(null)).toBe('未运行');
  });
});
