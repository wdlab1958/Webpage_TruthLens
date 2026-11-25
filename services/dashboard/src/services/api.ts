import axios, { AxiosError } from 'axios';
import { useAuthStore } from '../stores/authStore';

/**
 * Extract a human-readable error message from an API error response.
 * Handles FastAPI validation errors ({detail: [{type,loc,msg,input}]}),
 * custom error responses ({message: "..."}), and plain string details.
 */
export function getErrorMessage(err: unknown, fallback = 'An error occurred'): string {
  if (!err || typeof err !== 'object') return fallback;
  const axiosErr = err as AxiosError<any>;
  const data = axiosErr.response?.data;
  if (!data) return axiosErr.message || fallback;

  // Custom error format: {message: "..."}
  if (typeof data.message === 'string') return data.message;
  if (data.message && typeof data.message === 'object' && typeof data.message.message === 'string') {
    return data.message.message;
  }

  // FastAPI detail: string
  if (typeof data.detail === 'string') return data.detail;

  // FastAPI validation errors: {detail: [{msg: "...", loc: [...]}]}
  if (Array.isArray(data.detail)) {
    return data.detail
      .map((d: any) => {
        const field = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : '';
        return field ? `${field}: ${d.msg}` : d.msg;
      })
      .join(', ');
  }

  // Fallback: try to stringify if it's an object
  if (typeof data.detail === 'object') return JSON.stringify(data.detail);

  return fallback;
}

const api = axios.create({
  baseURL: '/api/v1',
  timeout: 300000,
});

api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().token;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401) {
      useAuthStore.getState().logout();
      window.location.href = '/login';
    }
    // Normalize FastAPI validation errors so .message is always a string
    if (err.response?.data && Array.isArray(err.response.data.detail)) {
      err.response.data.message = err.response.data.detail
        .map((d: any) => {
          const field = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : '';
          return field ? `${field}: ${d.msg}` : (d.msg || String(d));
        })
        .join(', ');
    }
    return Promise.reject(err);
  },
);

export const authApi = {
  login: (email: string, password: string) =>
    api.post('/auth/login', { email, password }),
  register: (email: string, password: string, name: string) =>
    api.post('/auth/register', { email, password, name }),
  requestCode: (email: string) =>
    api.post('/auth/request-code', { email }),
  verifyCode: (email: string, code: string) =>
    api.post('/auth/verify-code', { email, code }),
};

export const detectApi = {
  upload: (file: File, mode = 'standard') => {
    const form = new FormData();
    form.append('file', file);
    return api.post(`/detect/async/v2?analysis_mode=${mode}`, form, {
      timeout: 600000,
    });
  },
  asyncAnalyze: (url: string, mode = 'standard') =>
    api.post('/detect/url', { url, analysis_mode: mode }),
  getStatus: (jobId: string) => api.get(`/detect/status/v2/${jobId}`),
};

export const historyApi = {
  list: (page: number, limit: number, search?: string) =>
    api.get('/detect/history', { params: { page, limit, search: search || undefined } }),
  create: (data: { media_type: string; verdict: string; confidence: number; processing_time_ms: number }) =>
    api.post('/detect/history', data),
  update: (entryId: string, data: { media_type?: string; verdict?: string; confidence?: number; processing_time_ms?: number }) =>
    api.put(`/detect/history/${entryId}`, data),
  delete: (entryId: string) =>
    api.delete(`/detect/history/${entryId}`),
  clearAll: () =>
    api.delete('/detect/history'),
};

export const reportApi = {
  generate: (jobId: string, language = 'ko', format = 'pdf') =>
    api.post(`/report/generate/${jobId}`, null, {
      params: { language, report_format: format },
      timeout: 360000,
    }),
  download: (jobId: string, format = 'pdf') =>
    api.get(`/report/download/${jobId}`, {
      params: { format },
      responseType: 'blob',
      timeout: 360000,
    }),
  previewUrl: (jobId: string) => `/api/v1/report/preview/${jobId}`,
};

export const usageApi = {
  getStats: (start?: string, end?: string) =>
    api.get('/usage/stats', { params: { start, end } }),
};

export const usersApi = {
  getProfile: () => api.get('/users/me'),
  listUsers: () => api.get('/users'),
  createUser: (data: { email: string; password: string; name: string; role?: string }) =>
    api.post('/users', data),
  updateUser: (userId: string, data: { name?: string; email?: string; role?: string; isActive?: boolean }) =>
    api.put(`/users/${userId}`, data),
  updateRole: (userId: string, role: string) =>
    api.put(`/users/${userId}/role`, { role }),
  resetPassword: (userId: string, password: string) =>
    api.put(`/users/${userId}/reset-password`, { password }),
  deleteUser: (userId: string) =>
    api.delete(`/users/${userId}`),
  regenerateApiKey: () => api.put('/users/me/api-key'),
  changePassword: (currentPassword: string, newPassword: string) =>
    api.put('/users/me/password', { currentPassword, newPassword }),
};

export const organizationsApi = {
  getMyOrg: () => api.get('/organizations/me'),
  getMyQuota: () => api.get('/organizations/me/quota'),
  listAll: (includeTest = false) => api.get('/organizations', { params: includeTest ? { include_test: true } : undefined }),
  create: (data: { name: string; description?: string; plan?: string }) =>
    api.post('/organizations', data),
  update: (orgId: string, data: { name?: string; description?: string; plan?: string; monthlyQuota?: number; isActive?: boolean; quotaResetDay?: number }) =>
    api.put(`/organizations/${orgId}`, data),
  updatePlan: (orgId: string, plan: string, monthlyQuota: number) =>
    api.put(`/organizations/${orgId}/plan`, { plan, monthlyQuota }),
  resetUsage: (orgId: string) =>
    api.put(`/organizations/${orgId}/reset-usage`),
  delete: (orgId: string) =>
    api.delete(`/organizations/${orgId}`),
};

export const agentsApi = {
  getConfig: () => api.get('/agents/config'),
  updateConfig: (data: any) => api.put('/agents/config', data),
  getComparison: () => api.get('/agents/comparison'),
};

export const pipelineApi = {
  getConfig: () => api.get('/pipeline/config'),
  updateConfig: (data: any) => api.put('/pipeline/config', data),
};

export const autogenApi = {
  getConfig: () => api.get('/autogen/config'),
  updateConfig: (data: any) => api.put('/autogen/config', data),
  getDebateHistory: () => api.get('/debate/history'),
};

export const ollamaApi = {
  getConfig: () => api.get('/ollama/config'),
  updateConfig: (data: any) => api.put('/ollama/config', data),
  getStatus: () => api.get('/ollama/status'),
  getModels: () => api.get('/ollama/models'),
  pullModel: (name: string) => api.post('/ollama/pull', { name }),
  deleteModel: (name: string) => api.delete(`/ollama/models/${name}`),
};

export const inferenceApi = {
  getStatus: () => api.get('/inference/status'),
  getEngine: () => api.get('/inference/engine'),
  getModels: () => api.get('/inference/models'),
  getConfig: () => api.get('/inference/config'),
  getModelMap: () => api.get('/inference/model-map'),
  switchEngine: (engine: string, base_url?: string) =>
    api.post('/inference/switch', { engine, base_url }),
};

export const adagApi = {
  getStatus: () => api.get('/adag/status'),
  getResults: (page?: number, limit?: number) =>
    api.get('/adag/results', { params: { page: page ?? 1, limit: limit ?? 20 } }),
  runTest: (data: any) => api.post('/adag/run', data),
  getTrace: (runId: string) => api.get(`/adag/trace/${runId}`),
};

export const mcSimApi = {
  simulate: (config: { n_samples: number; step: number; mc_runs: number; noise_std: number; enabled_methods: string[] }) =>
    api.post('/mc-fusion/simulate', config, { timeout: 600000 }),
  apply: (weights: { visual: number; audio: number; biological: number }) =>
    api.post('/mc-fusion/apply', { weights }),
};

// ============================================================================
// Rev 3.0 — 신규 API 엔드포인트
// ============================================================================

export const dmDetectionApi = {
  getResults: () => api.get('/detection/dm'),
  getDetail: (jobId: string) => api.get(`/detection/dm/${jobId}`),
  getSourceClassification: (jobId: string) => api.get(`/detection/dm/${jobId}/source`),
};

export const audioForensicsApi = {
  getResults: () => api.get('/detection/audio-forensics'),
  getDetail: (jobId: string) => api.get(`/detection/audio-forensics/${jobId}`),
  getSpectrogram: (jobId: string) => api.get(`/detection/audio-forensics/${jobId}/spectrogram`),
};

export const xaiApi = {
  getDeepDive: (jobId?: string) => api.get('/xai/deep-dive', { params: { job_id: jobId } }),
  getShapValues: (jobId: string) => api.get(`/xai/shap/${jobId}`),
  getGradCam: (jobId: string) => api.get(`/xai/grad-cam/${jobId}`),
  getBayesian: (jobId: string) => api.get(`/xai/bayesian/${jobId}`),
};

export const realtimeApi = {
  getStatus: () => api.get('/realtime/status'),
  start: (config?: { mode?: string; source_url?: string }) => api.post('/realtime/start', config),
  stop: () => api.post('/realtime/stop'),
  getTimeline: () => api.get('/realtime/timeline'),
  getAlerts: () => api.get('/realtime/alerts'),
};

export const threatIntelApi = {
  getMatrix: () => api.get('/threat-intel/matrix'),
  getToolDetail: (toolId: string) => api.get(`/threat-intel/tools/${toolId}`),
  getCoverage: () => api.get('/threat-intel/coverage'),
};

export const forensicReportApi = {
  getData: () => api.get('/forensic-report/data'),
  exportPdf: (templateId: string, analysisId: string) =>
    api.post('/forensic-report/export', { template_id: templateId, analysis_id: analysisId }, { responseType: 'blob' }),
  verifyHashChain: (jobId: string) => api.get(`/forensic-report/verify/${jobId}`),
};

export const fingerprintApi = {
  getData: () => api.get('/fingerprint-db'),
  register: (file: File, metadata?: Record<string, string>) => {
    const form = new FormData();
    form.append('file', file);
    if (metadata) form.append('metadata', JSON.stringify(metadata));
    return api.post('/fingerprint-db/register', form);
  },
  search: (file: File, threshold?: number) => {
    const form = new FormData();
    form.append('file', file);
    if (threshold) form.append('threshold', String(threshold));
    return api.post('/fingerprint-db/search', form);
  },
  getMatches: (fingerprintId: string) => api.get(`/fingerprint-db/${fingerprintId}/matches`),
};

// Module #39 — Model Fingerprinter
export const modelFingerprinterApi = {
  getStatus: () => api.get('/fingerprinter/status'),
  analyze: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return api.post('/fingerprinter/analyze', form, { timeout: 120000 });
  },
  getProfiles: () => api.get('/fingerprinter/profiles'),
  getResults: () => api.get('/fingerprinter/results'),
};

export const threeClassApi = {
  getResults: () => api.get('/detection/three-class'),
  getDetail: (jobId: string) => api.get(`/detection/three-class/${jobId}`),
};

export const proactiveDefenseApi = {
  protect: (file: File, targetModels?: string[]) => {
    const form = new FormData();
    form.append('file', file);
    if (targetModels) form.append('target_models', JSON.stringify(targetModels));
    return api.post('/defense/protect', form);
  },
  getStatus: () => api.get('/defense/status'),
};

export const modelDistillationApi = {
  getStatus: () => api.get('/distillation/status'),
  startDistillation: (config: any) => api.post('/distillation/start', config),
  getModels: () => api.get('/distillation/models'),
};

// ============================================================================
// Rev 4.0 — Multi-Agent Framework API (P0/P1)
// ============================================================================

export const multiAgentApi = {
  getFrameworks: () => api.get('/multi-agent/frameworks'),
  getConfig: () => api.get('/multi-agent/config'),
  updateConfig: (data: { framework: string; enabled: boolean }) =>
    api.put('/multi-agent/config', data),
  getAgentTree: () => api.get('/multi-agent/agent-tree'),
  getGuardrails: () => api.get('/multi-agent/guardrails'),
  getOptimizations: () => api.get('/multi-agent/optimizations'),
  // DSPy
  runDspyOptimization: () => api.post('/multi-agent/dspy/optimize', {}, { timeout: 600000 }),
  getDspyStatus: () => api.get('/multi-agent/dspy/status'),
  // LlamaIndex RAG
  rebuildRagIndex: () => api.post('/multi-agent/rag/rebuild', {}, { timeout: 300000 }),
  queryRag: (query: string) => api.post('/multi-agent/rag/query', { query }),
  getRagStats: () => api.get('/multi-agent/rag/stats'),
  // Guardrails
  getGuardrailStats: () => api.get('/multi-agent/guardrails/stats'),
  // A2A
  getA2aStatus: () => api.get('/multi-agent/a2a/status'),
  getA2aCapabilities: () => api.get('/multi-agent/a2a/capabilities'),
};

export default api;
