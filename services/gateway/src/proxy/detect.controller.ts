import {
  Controller,
  Post,
  UseGuards,
  Req,
  Res,
  UploadedFile,
  UseInterceptors,
  HttpException,
  HttpStatus,
} from '@nestjs/common';
import { FileInterceptor } from '@nestjs/platform-express';
import { Request, Response } from 'express';
import { JwtAuthGuard } from '../auth/jwt-auth.guard';
import { QuotaGuard } from './quota.guard';
import { CacheService } from './cache.service';

@Controller('api/v1/detect')
@UseGuards(JwtAuthGuard, QuotaGuard)
export class DetectController {
  constructor(private readonly cacheService: CacheService) {}

  @Post('upload')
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
      return res.json({ ...cached, cached: true, file_hash: fileHash });
    }

    // Forward to ai-core via HTTP
    const aiCoreUrl = process.env.AI_CORE_URL || 'http://ai-core:8000';
    const FormData = require('form-data');
    const form = new FormData();
    form.append('file', file.buffer, { filename: file.originalname, contentType: file.mimetype });

    try {
      const fetch = (await import('node-fetch')).default;
      const response = await fetch(`${aiCoreUrl}/detect/upload`, {
        method: 'POST',
        body: form,
        headers: form.getHeaders(),
      });

      const result = await response.json();

      // Cache the result for duplicate detection
      await this.cacheService.setDuplicateResult(fileHash, result);

      return res.status(response.status).json(result);
    } catch (error) {
      throw new HttpException(
        'AI Core service unavailable',
        HttpStatus.SERVICE_UNAVAILABLE,
      );
    }
  }
}
