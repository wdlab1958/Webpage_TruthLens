import axios, { AxiosInstance } from 'axios';
import * as fs from 'fs';
import * as path from 'path';

export interface TruthLensConfig {
  baseUrl: string;
  apiKey: string;
  timeout?: number;
}

export interface AnalysisResult {
  jobId: string;
  status: 'PENDING' | 'PROCESSING' | 'DONE' | 'FAILED';
  verdict?: 'REAL' | 'FAKE' | 'UNCERTAIN';
  confidence?: number;
  modalityScores?: Record<string, number>;
  evidenceChain?: Array<{ modality: string; finding: string; score: number }>;
  explanation?: string;
  processingTimeMs?: number;
}

export interface HistoryResult {
  items: Array<{
    id: string;
    job_id: string;
    media_type: string;
    verdict: string;
    confidence: number;
    created_at: string;
    processing_time_ms: number;
  }>;
  total: number;
}

export interface QuotaResult {
  allowed: boolean;
  remaining: number;
}

export class TruthLensError extends Error {
  constructor(
    message: string,
    public statusCode?: number,
    public detail?: string,
  ) {
    super(message);
    this.name = 'TruthLensError';
  }
}

export class TruthLensClient {
  private client: AxiosInstance;

  constructor(config: TruthLensConfig) {
    this.client = axios.create({
      baseURL: config.baseUrl.replace(/\/$/, ''),
      timeout: config.timeout || 300000,
      headers: {
        'X-API-Key': config.apiKey,
      },
    });

    this.client.interceptors.response.use(
      (res) => res,
      (err) => {
        const status = err.response?.status;
        const detail = err.response?.data?.detail || err.message;
        throw new TruthLensError(`Request failed: ${detail}`, status, detail);
      },
    );
  }

  async analyzeFile(
    filePath: string,
    options?: { mode?: 'rapid' | 'standard' | 'precise' },
  ): Promise<AnalysisResult> {
    const mode = options?.mode || 'standard';
    const FormData = (await import('form-data')).default;
    const form = new FormData();
    form.append('file', fs.createReadStream(filePath), path.basename(filePath));

    const res = await this.client.post(
      `/api/v1/detect/upload?analysis_mode=${mode}`,
      form,
      { headers: form.getHeaders() },
    );

    return this.mapResult(res.data);
  }

  async analyzeUrl(
    url: string,
    options?: { mode?: 'rapid' | 'standard' | 'precise' },
  ): Promise<AnalysisResult> {
    const mode = options?.mode || 'standard';
    const res = await this.client.post('/api/v1/detect/async', {
      url,
      analysis_mode: mode,
    });
    return this.mapResult(res.data);
  }

  async getStatus(jobId: string): Promise<AnalysisResult> {
    const res = await this.client.get(`/api/v1/detect/status/v2/${jobId}`);
    return this.mapResult(res.data);
  }

  async waitForResult(
    jobId: string,
    options?: { pollInterval?: number; timeout?: number },
  ): Promise<AnalysisResult> {
    const interval = options?.pollInterval || 2000;
    const timeout = options?.timeout || 300000;
    const start = Date.now();

    while (Date.now() - start < timeout) {
      const result = await this.getStatus(jobId);
      if (result.status === 'DONE' || result.status === 'FAILED') {
        return result;
      }
      await new Promise((r) => setTimeout(r, interval));
    }

    throw new TruthLensError('Analysis timed out', undefined, 'TIMEOUT');
  }

  async getHistory(params?: {
    page?: number;
    limit?: number;
    search?: string;
  }): Promise<HistoryResult> {
    const res = await this.client.get('/api/v1/detect/history', { params });
    return res.data;
  }

  async generateReport(
    jobId: string,
    options?: { language?: string; format?: 'pdf' | 'xlsx' },
  ): Promise<Buffer> {
    const language = options?.language || 'ko';
    const format = options?.format || 'pdf';

    await this.client.post(`/api/v1/report/generate/${jobId}`, null, {
      params: { language, report_format: format },
    });

    await new Promise((r) => setTimeout(r, 3000));

    const res = await this.client.get(`/api/v1/report/download/${jobId}`, {
      params: { format },
      responseType: 'arraybuffer',
    });

    return Buffer.from(res.data);
  }

  async getQuota(): Promise<QuotaResult> {
    const res = await this.client.get('/api/v1/organizations/me/quota');
    return res.data;
  }

  private mapResult(data: any): AnalysisResult {
    return {
      jobId: data.job_id || data.jobId,
      status: data.status,
      verdict: data.verdict,
      confidence: data.confidence,
      modalityScores: data.modality_scores,
      evidenceChain: data.evidence_chain,
      explanation: data.explanation,
      processingTimeMs: data.processing_time_ms,
    };
  }
}

export default TruthLensClient;
