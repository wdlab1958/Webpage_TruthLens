import { Controller, Get, Post, Put, Delete, Body, Param, UseGuards, Request } from '@nestjs/common';
import { ApiBearerAuth, ApiTags } from '@nestjs/swagger';
import { JwtAuthGuard } from '../auth/jwt-auth.guard';
import { RolesGuard } from '../auth/roles.guard';
import { Roles } from '../auth/roles.decorator';
import { OrganizationsService } from './organizations.service';

@ApiTags('organizations')
@ApiBearerAuth()
@Controller('api/v1/organizations')
@UseGuards(JwtAuthGuard, RolesGuard)
export class OrganizationsController {
  constructor(private readonly orgService: OrganizationsService) {}

  @Get('me')
  async getMyOrg(@Request() req: any) {
    return this.orgService.findById(req.user.orgId);
  }

  @Get('me/quota')
  async getMyQuota(@Request() req: any) {
    return this.orgService.checkQuota(req.user.orgId);
  }

  @Get()
  @Roles('ADMIN')
  async listAll() {
    return this.orgService.listAll();
  }

  @Post()
  @Roles('ADMIN')
  async create(@Body() body: { name: string; description?: string; plan?: string }) {
    return this.orgService.create(body);
  }

  @Put(':id')
  @Roles('ADMIN')
  async update(
    @Param('id') id: string,
    @Body() body: { name?: string; description?: string; plan?: string; monthlyQuota?: number; isActive?: boolean; quotaResetDay?: number },
  ) {
    return this.orgService.update(id, body);
  }

  @Put(':id/plan')
  @Roles('ADMIN')
  async updatePlan(
    @Param('id') id: string,
    @Body() body: { plan: string; monthlyQuota: number },
  ) {
    await this.orgService.updatePlan(id, body.plan, body.monthlyQuota);
    return { success: true };
  }

  @Put(':id/reset-usage')
  @Roles('ADMIN')
  async resetUsage(@Param('id') id: string) {
    await this.orgService.resetMonthlyUsage(id);
    return { success: true };
  }

  @Delete(':id')
  @Roles('ADMIN')
  async delete(@Param('id') id: string) {
    await this.orgService.delete(id);
    return { success: true };
  }
}
