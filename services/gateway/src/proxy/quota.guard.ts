import {
  Injectable,
  CanActivate,
  ExecutionContext,
  HttpException,
  HttpStatus,
} from '@nestjs/common';
import { OrganizationsService } from '../organizations/organizations.service';

@Injectable()
export class QuotaGuard implements CanActivate {
  constructor(private readonly orgService: OrganizationsService) {}

  async canActivate(context: ExecutionContext): Promise<boolean> {
    const request = context.switchToHttp().getRequest();
    const orgId = request.user?.orgId;

    if (!orgId) return true; // skip for unauthenticated

    const { allowed, remaining } = await this.orgService.checkQuota(orgId);

    if (!allowed) {
      throw new HttpException(
        {
          statusCode: HttpStatus.TOO_MANY_REQUESTS,
          message: `Monthly quota exceeded. Remaining: ${remaining}. Upgrade your plan.`,
          error: 'QUOTA_EXCEEDED',
        },
        HttpStatus.TOO_MANY_REQUESTS,
      );
    }

    // Increment usage after allowing
    await this.orgService.incrementUsage(orgId);

    return true;
  }
}
