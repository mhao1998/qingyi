import axios from 'axios';
import type {
  EvidenceItem,
  RunEvent,
  Task,
  TaskStateResponse,
} from '../types';

const http = axios.create({ baseURL: '/api', timeout: 120000 });

http.interceptors.response.use(
  (response) => response,
  (error) => {
    // 登录态失效时通知 AuthProvider 切回登录页，避免各页面各写一份跳转逻辑
    if (error?.response?.status === 401) {
      window.dispatchEvent(new Event('yf:unauthorized'));
    }
    return Promise.reject(error);
  },
);

export const api = {
  listTasks: () => http.get<Task[]>('/tasks').then((r) => r.data),
  // 任务列表用服务端分页：总量在 X-Total-Count 头里，翻页只取当前页
  listTasksPage: (limit: number, offset: number, keyword?: string) =>
    http.get<Task[]>('/tasks', { params: { limit, offset, keyword: keyword || undefined } }).then((r) => ({
      items: r.data,
      total: Number(r.headers['x-total-count'] ?? r.data.length),
    })),
  getTask: (id: string) => http.get<Task>(`/tasks/${id}`).then((r) => r.data),
  createTask: (payload: Record<string, unknown>) =>
    http.post<Task>('/tasks', payload).then((r) => r.data),
  runTask: (id: string) => http.post<TaskStateResponse>(`/tasks/${id}/run`).then((r) => r.data),
  cancelTask: (id: string) => http.post<Task>(`/tasks/${id}/cancel`).then((r) => r.data),
  deleteTask: (id: string) => http.delete(`/tasks/${id}`).then(() => undefined),
  getState: (id: string) => http.get<TaskStateResponse>(`/tasks/${id}/state`).then((r) => r.data),
  updateTaskBrief: (id: string, payload: Record<string, unknown>) =>
    http.put<TaskStateResponse>(`/tasks/${id}/brief`, payload).then((r) => r.data),
  getBriefHistory: (id: string) =>
    http.get<Array<Record<string, any>>>(`/tasks/${id}/brief/history`).then((r) => r.data),
  getBriefAdvice: (id: string) =>
    http.get<Record<string, any>>(`/tasks/${id}/brief/advice`).then((r) => r.data),
  getGateAdvice: (id: string) =>
    http.get<Record<string, any>>(`/tasks/${id}/gate-advice`).then((r) => r.data),
  resumeGate: (id: string, gate: string, body: Record<string, unknown>) =>
    http.post<TaskStateResponse>(`/tasks/${id}/gates/${gate}/resume`, body).then((r) => r.data),
  regenerateMaterial: (id: string, needId: string) =>
    http.post(`/tasks/${id}/materials/${needId}/regenerate`).then((r) => r.data),
  getEvents: (id: string) =>
    http.get<{ events: RunEvent[] }>(`/tasks/${id}/events`).then((r) => r.data.events),
  getEvidence: (id: string) =>
    http.get<{ evidence: EvidenceItem[] }>(`/tasks/${id}/evidence`).then((r) => r.data.evidence),
  getPackage: (id: string, format: 'json' | 'markdown') =>
    http.get<Record<string, any>>(`/tasks/${id}/package`, { params: { format } }).then((r) => r.data),
  getTaskMaterials: (taskId: string) =>
    http.get<Record<string, any>>(`/tasks/${taskId}/materials`).then((r) => r.data),
  decideMaterial: (taskId: string, needId: string, payload: Record<string, unknown>) =>
    http.post<Record<string, any>>(`/tasks/${taskId}/materials/${needId}/decision`, payload).then((r) => r.data),
  revokeMaterialDecision: (taskId: string, needId: string) =>
    http.delete<Record<string, any>>(`/tasks/${taskId}/materials/${needId}/decision`).then((r) => r.data),
  previewContent: (taskId: string) =>
    http.post<Record<string, any>>(`/tasks/${taskId}/content/preview`).then((r) => r.data),
  updateContent: (taskId: string, payload: Record<string, unknown>) =>
    http.put<Record<string, any>>(`/tasks/${taskId}/content`, payload).then((r) => r.data),
  rereviewTask: (taskId: string) =>
    http.post<Record<string, any>>(`/tasks/${taskId}/re-review`).then((r) => r.data),
  recordAmazonRun: (taskId: string, payload: Record<string, unknown>) =>
    http.post<Record<string, any>>(`/tasks/${taskId}/amazon-runs`, payload).then((r) => r.data),
  listMaterials: (productId = '') =>
    http.get<Record<string, any>>('/materials', { params: { product_id: productId } }).then((r) => r.data),
  listRules: (platform = '') =>
    http.get<Record<string, any>>('/rules', { params: { platform } }).then((r) => r.data),
  getPlatformTools: () => http.get<Record<string, any>>('/mcp-platform/tools').then((r) => r.data),
  getPlatformStatus: () =>
    http.get<Record<string, any>>('/mcp-platform/status', { timeout: 10000 }).then((r) => r.data),
  searchPlatformTools: (q: string, limit = 5) =>
    http.get<Record<string, any>>('/mcp-platform/tools/search', { params: { q, limit } }).then((r) => r.data),
  getSkills: () => http.get<Record<string, any>>('/skills').then((r) => r.data),
  getAgentIntents: () => http.get<Record<string, any>>('/agents/intents').then((r) => r.data),
  routeAgent: (payload: { intent: string; platform: string; inputs: string[] }) =>
    http.post<Record<string, any>>('/agents/route', payload).then((r) => r.data),
  getEvalSummary: () => http.get<Record<string, any>>('/eval/summary').then((r) => r.data),
  getEvalOnline: (days: number) =>
    http.get<Record<string, any>>('/eval/online', { params: { days } }).then((r) => r.data),
  getEvalBadCases: (limit = 50) =>
    http.get<Record<string, any>>('/eval/bad-cases', { params: { limit } }).then((r) => r.data),
  getCnCandidates: () => http.get<Record<string, any>>('/cn-candidates').then((r) => r.data),
  listCandidates: (params: Record<string, unknown>) =>
    http.get<Record<string, any>>('/candidates', { params }).then((r) => r.data),
  getCandidate: (candidateId: string) =>
    http.get<Record<string, any>>(`/candidates/${candidateId}`).then((r) => r.data),
  collectCandidates: (payload: Record<string, unknown>) =>
    http.post<Record<string, any>>('/candidates/collect', payload, { timeout: 180000 }).then((r) => r.data),
  getCandidateScorecard: (candidateId: string) =>
    http.get<Record<string, any>>(`/qualification/${candidateId}/scorecard`).then((r) => r.data),
  getQualification: (candidateId: string) =>
    http.get<Record<string, any>>(`/qualification/${candidateId}`).then((r) => r.data),
  runQualification: (candidateId: string) =>
    http.post<Record<string, any>>(`/qualification/${candidateId}/run`).then((r) => r.data),
  listQualificationQueue: () =>
    http.get<{ queue: Record<string, any>[]; total: number }>('/qualification/queue').then((r) => r.data),
  enqueueCandidates: (candidateIds: string[], source = '选品池') =>
    http
      .post<Record<string, any>>('/qualification/queue', { candidate_ids: candidateIds, source })
      .then((r) => r.data),
  dequeueCandidate: (candidateId: string) =>
    http.delete(`/qualification/queue/${candidateId}`).then(() => undefined),
  submitQualificationDecision: (
    candidateId: string,
    decision: 'approved' | 'rejected',
    reason: string,
  ) =>
    http
      .post<Record<string, any>>(`/qualification/${candidateId}/decision`, { decision, reason })
      .then((r) => r.data),
  resetQualificationDecision: (candidateId: string) =>
    http.delete(`/qualification/${candidateId}/decision`).then(() => undefined),
  promoteCandidate: (candidateId: string) =>
    http.post<Task>(`/qualification/${candidateId}/promote`).then((r) => r.data),
  getEvalTask: (taskId: string) =>
    http.get<Record<string, any>>(`/eval/task/${taskId}`).then((r) => r.data),
  getEvalTasksOverview: (limit = 20) =>
    http.get<Record<string, any>>('/eval/tasks-overview', { params: { limit } }).then((r) => r.data),
  getEvalHistory: (limit = 10) =>
    http.get<Record<string, any>>('/eval/history', { params: { limit } }).then((r) => r.data),
  getReviewAnalysis: (productId: string) =>
    http
      .get<Record<string, any>>('/ops/review-analysis', { params: { product_id: productId } })
      .then((r) => r.data),
  getAdDiagnosis: (productId: string) =>
    http
      .get<Record<string, any>>('/ops/ad-diagnosis', { params: { product_id: productId } })
      .then((r) => r.data),
  shopeeStatus: () => http.get<Record<string, any>>('/shopee/status').then((r) => r.data),
  shopeeCategories: (site: string, language = 'zh-CN') =>
    http.get<Record<string, any>>('/shopee/categories', { params: { site, language } }).then((r) => r.data),
  shopeeSiteOverview: (site: string, days = 7, endDate = '') =>
    http
      .get<Record<string, any>>('/shopee/site-overview', { params: { site, days, end_date: endDate } })
      .then((r) => r.data),
  shopeeCategoryOverview: (site: string, level = 1, date = '') =>
    http
      .get<Record<string, any>>('/shopee/category-overview', { params: { site, level, date } })
      .then((r) => r.data),
  shopeeItemRanking: (params: Record<string, unknown>) =>
    http.get<Record<string, any>>('/shopee/item-ranking', { params }).then((r) => r.data),
  shopeeWordRanking: (params: Record<string, unknown>) =>
    http.get<Record<string, any>>('/shopee/word-ranking', { params }).then((r) => r.data),
};
