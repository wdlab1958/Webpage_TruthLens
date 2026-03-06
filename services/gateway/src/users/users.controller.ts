import {
  Controller,
  Get,
  Post,
  Put,
  Delete,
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

  @Post()
  @Roles('ADMIN')
  async createUser(
    @Request() req: any,
    @Body() body: { email: string; password: string; name: string; role?: 'ADMIN' | 'ANALYST' | 'VIEWER' },
  ) {
    const user = await this.usersService.create({
      email: body.email,
      password: body.password,
      name: body.name,
      orgId: req.user.orgId,
      role: body.role || 'VIEWER',
    });
    const { passwordHash, ...result } = user;
    return result;
  }

  @Put(':id')
  @Roles('ADMIN')
  async updateUser(
    @Param('id') id: string,
    @Body() body: { name?: string; email?: string; role?: 'ADMIN' | 'ANALYST' | 'VIEWER'; isActive?: boolean },
  ) {
    const user = await this.usersService.updateUser(id, body);
    const { passwordHash, ...result } = user;
    return result;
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

  @Put(':id/reset-password')
  @Roles('ADMIN')
  async resetPassword(
    @Param('id') id: string,
    @Body('password') password: string,
  ) {
    await this.usersService.resetPassword(id, password);
    return { success: true };
  }

  @Delete(':id')
  @Roles('ADMIN')
  async deleteUser(@Param('id') id: string, @Request() req: any) {
    if (id === req.user.userId) {
      return { error: 'Cannot delete your own account' };
    }
    await this.usersService.deleteUser(id);
    return { success: true };
  }

  @Put('me/api-key')
  async regenerateApiKey(@Request() req: any) {
    const newKey = await this.usersService.regenerateApiKey(req.user.userId);
    return { apiKey: newKey };
  }
}
