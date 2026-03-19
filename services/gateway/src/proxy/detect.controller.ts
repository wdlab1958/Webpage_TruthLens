import {
  Controller,
  Post,
  Get,
  Body,
  Param,
  UseGuards,
  Req,
  Res,
  UploadedFile,
  UseInterceptors,
  HttpException,
  HttpStatus,
  Query,
} from '@nestjs/common';
import { SkipThrottle } from '@nestjs/throttler';
import { FileInterceptor } from '@nestjs/platform-express';
import { Request, Response } from 'express';
import { JwtAuthGuard } from '../auth/jwt-auth.guard';
import { QuotaGuard } from './quota.guard';
import { CacheService } from './cache.service';

const AI_CORE_URL = process.env.AI_CORE_URL || 'http://localhost:8200';

async function proxyToAiCore(path: string, method: string, body?: any, headers?: any): Promise<any> {
  const fetch = (await import('node-fetch')).default;
  const response = await fetch(`${AI_CORE_URL}${path}`, {
    method,
    body: body ? JSON.stringify(body) : undefined,
    headers: { 'Content-Type': 'application/json', ...headers },
  });
  return { status: response.status, data: await response.json() };
}

@Controller('api/v1/detect')
@UseGuards(JwtAuthGuard)
export class DetectController {
  constructor(private readonly cacheService: CacheService) {}

  @Post('url')
  @UseGuards(QuotaGuard)
  async detectUrl(@Body() body: any, @Res() res: Response) {
    try {
      const { status, data } = await proxyToAiCore('/detect/url', 'POST', body);
      // AI core returns task_id; frontend expects job_id
      const normalized = { ...data, job_id: data.job_id ?? data.task_id };
      return res.status(status).json(normalized);
    } catch (error) {
      throw new HttpException('AI Core service unavailable', HttpStatus.SERVICE_UNAVAILABLE);
    }
  }

  /** Normalize AI core status → gateway contract expected by frontend */
  private normalizeStatus(data: any): any {
    const statusMap: Record<string, string> = {
      completed: 'DONE',
      failed: 'FAILED',
      processing: 'PROCESSING',
      queued: 'QUEUED',
    };
    const rawStatus = data?.status ?? '';
    const mappedStatus = statusMap[rawStatus] ?? rawStatus.toUpperCase();
    // progress may be a number (old format) or object {progress, step} (v2 format)
    const progressObj = data?.progress;
    const rawProgress = typeof progressObj === 'object' && progressObj !== null
      ? (progressObj.progress ?? 0)
      : (typeof progressObj === 'number' ? progressObj : 0);
    const rawStep = typeof progressObj === 'object' && progressObj !== null
      ? (progressObj.step ?? data?.step ?? '')
      : (data?.step ?? '');
    return {
      ...data,
      job_id: data.job_id ?? data.task_id,
      status: mappedStatus,
      progress: { progress: rawProgress, step: rawStep },
    };
  }

  @SkipThrottle()
  @Get('status/v2/:id')
  async getStatusV2(@Param('id') id: string, @Res() res: Response) {
    try {
      const { status, data } = await proxyToAiCore(`/detect/status/v2/${id}`, 'GET');
      if (status === 404) return res.status(200).json({ status: 'UNKNOWN', progress: { progress: 0, step: '' } });
      return res.status(status).json(this.normalizeStatus(data));
    } catch (error) {
      return res.status(200).json({ status: 'UNKNOWN', progress: { progress: 0, step: '' } });
    }
  }

  @Get('analytics')
  async getAnalytics(@Query() query: any, @Res() res: Response) {
    try {
      const params = new URLSearchParams(query).toString();
      const { status, data } = await proxyToAiCore(`/ai/detect/analytics${params ? '?' + params : ''}`, 'GET');
      return res.status(status).json(data);
    } catch (error) {
      throw new HttpException('AI Core service unavailable', HttpStatus.SERVICE_UNAVAILABLE);
    }
  }

  @Post('upload')
  @UseGuards(QuotaGuard)
  @UseInterceptors(FileInterceptor('file'))
  async uploadAndDetect(
    @UploadedFile() file: Express.Multer.File,
    @Req() req: Request,
    @Res() res: Response,
  ) {
    if (!file) {
      throw new HttpException('No file uploaded', HttpStatus.BAD_REQUEST);
    }

    // Check duplicate file hash
    const fileHash = this.cacheService.computeFileHash(file.buffer);
    const cached = await this.cacheService.getDuplicateResult(fileHash);
    if (cached) {
      const c = cached as any;
      return res.status(200).json({ ...c, job_id: c.job_id ?? c.task_id, cached: true, file_hash: fileHash });
    }

    // Forward to ai-core via HTTP
    const FormData = require('form-data');
    const form = new FormData();
    form.append('file', file.buffer, { filename: file.originalname, contentType: file.mimetype });

    try {
      const fetch = (await import('node-fetch')).default;
      // Extract analysis_mode from query params (rapid/standard/precise)
      const analysisMode = req.query.analysis_mode || 'standard';
      // Use /detect/async/v2 with analysis_mode to enable mode-based routing
      const response = await fetch(`${AI_CORE_URL}/detect/async/v2?analysis_mode=${analysisMode}`, {
        method: 'POST',
        body: form,
        headers: form.getHeaders(),
      });

      const result = await response.json() as any;

      // Normalize task_id → job_id for frontend
      const normalized = { ...result, job_id: result.job_id ?? result.task_id };
      return res.status(200).json(normalized);
    } catch (error) {
      throw new HttpException(
        'AI Core service unavailable',
        HttpStatus.SERVICE_UNAVAILABLE,
      );
    }
  }
}
