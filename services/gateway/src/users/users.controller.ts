import {
  Controller,
  Get,
  Put,
  Param,
  Body,
  UseGuards,
  Request,
} from '@nestjs/common';
import { ApiBearerAuth, ApiTags } from '@nestjs/swagger';
import { JwtAuthGuard } from '../auth/jwt-auth.guard';
import { RolesGuard } from '../auth/roles.guard';
import { Roles } from '../auth/roles.decorator';
import { UsersService } from './users.service';

@ApiTags('users')
@ApiBearerAuth()
@Controller('api/v1/users')
@UseGuards(JwtAuthGuard, RolesGuard)
export class UsersController {
  constructor(private readonly usersService: UsersService) {}

  @Get('me')
  async getProfile(@Request() req: any) {
    const user = await this.usersService.findById(req.user.userId);
    if (!user) return { error: 'User not found' };
    const { passwordHash, ...profile } = user;
    return profile;
  }

  @Get()
  @Roles('ADMIN')
  async listUsers(@Request() req: any) {
    const users = await this.usersService.listUsers(req.user.orgId);
    return users.map(({ passwordHash, ...u }) => u);
  }

  @Put(':id/role')
  @Roles('ADMIN')
  async updateRole(
    @Param('id') id: string,
    @Body('role') role: 'ADMIN' | 'ANALYST' | 'VIEWER',
  ) {
    await this.usersService.updateRole(id, role);
    return { success: true };
  }

  @Put('me/api-key')
  async regenerateApiKey(@Request() req: any) {
    const newKey = await this.usersService.regenerateApiKey(req.user.userId);
    return { apiKey: newKey };
  }
}
