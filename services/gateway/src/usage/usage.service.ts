import { Injectable } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository, Between } from 'typeorm';
import { ApiUsage } from './api-usage.entity';

@Injectable()
export class UsageService {
  constructor(
    @InjectRepository(ApiUsage)
    private readonly usageRepo: Repository<ApiUsage>,
  ) {}

  async log(data: {
    orgId: string;
    userId?: string;
    endpoint: string;
    method: string;
    statusCode: number;
    responseTimeMs: number;
    requestSize?: number;
  }): Promise<void> {
    const record = this.usageRepo.create(data);
    await this.usageRepo.save(record);
  }

  async getUsageStats(orgId: string, startDate: Date, endDate: Date) {
    const records = await this.usageRepo.find({
      where: {
        orgId,
        createdAt: Between(startDate, endDate),
      },
    });

    const totalRequests = records.length;
    const avgResponseTime =
      totalRequests > 0
        ? records.reduce((sum, r) => sum + r.responseTimeMs, 0) / totalRequests
        : 0;

    const byEndpoint: Record<string, number> = {};
    for (const r of records) {
      byEndpoint[r.endpoint] = (byEndpoint[r.endpoint] || 0) + 1;
    }

    const byDay: Record<string, number> = {};
    for (const r of records) {
      const day = r.createdAt.toISOString().split('T')[0];
      byDay[day] = (byDay[day] || 0) + 1;
    }

    return {
      totalRequests,
      avgResponseTimeMs: Math.round(avgResponseTime),
      byEndpoint,
      byDay,
      period: {
        start: startDate.toISOString(),
        end: endDate.toISOString(),
      },
    };
  }
}
