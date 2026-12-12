/** 任务与合规状态的统一文案/颜色映射，避免各页面直接暴露后端枚举。 */

export const TASK_STATUS_LABEL: Record<string, string> = {
  CREATED: '待启动',
  RUNNING: '运行中',
  WAITING_GATE: '等待人工确认',
  COMPLETED: '已完成',
  REVIEW_STALE: '审核已过期',
  FAILED: '失败',
  REJECTED: '已驳回',
  CANCELLED: '已取消',
};

export const TASK_STATUS_COLOR: Record<string, string> = {
  CREATED: 'default',
  RUNNING: 'processing',
  WAITING_GATE: 'gold',
  COMPLETED: 'green',
  REVIEW_STALE: 'orange',
  FAILED: 'red',
  REJECTED: 'red',
  CANCELLED: 'default',
};

export const COMPLIANCE_STATUS_LABEL: Record<string, string> = {
  PASSED: '通过',
  WARNING: '有警告',
  ERROR: '不通过',
  NOT_RUN: '未运行',
  STALE: '已过期',
};

export const taskStatusLabel = (status?: string | null) =>
  status ? TASK_STATUS_LABEL[status] || status : '—';

export const taskStatusColor = (status?: string | null) =>
  (status && TASK_STATUS_COLOR[status]) || 'default';

export const complianceStatusLabel = (status?: string | null) =>
  status ? COMPLIANCE_STATUS_LABEL[status] || status : '未运行';
