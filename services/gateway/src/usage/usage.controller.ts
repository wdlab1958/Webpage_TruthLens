import { Controller, Get, Query, UseGuards, Request } from '@nestjs/common';
import { ApiBearerAuth, ApiTags } from '@nestjs/swagger';
import { JwtAuthGuard } from '../auth/jwt-auth.guard';
import { RolesGuard } from '../auth/roles.guard';
import { Roles } from '../auth/roles.decorator';
import { UsageService } from './usage.service';

@ApiTags('usage')
@ApiBearerAuth()
@Controller('api/v1/usage')
@UseGuards(JwtAuthGuard, RolesGuard)
export class UsageController {
  constructor(private readonly usageService: UsageService) {}

  @Get('stats')
  @Roles('ADMIN', 'ANALYST', 'USER')
  async getStats(
    @Request() req: any,
    @Query('start') start?: string,
    @Query('end') end?: string,
  ) {
    const startDate = start ? new Date(start) : new Date(Date.now() - 30 * 86400000);
    const endDate = end ? new Date(end) : new Date();
    return this.usageService.getUsageStats(req.user.orgId, startDate, endDate);
  }
}
