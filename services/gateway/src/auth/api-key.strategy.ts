import { Injectable, UnauthorizedException } from '@nestjs/common';
import { PassportStrategy } from '@nestjs/passport';
import { Strategy } from 'passport-strategy';
import { Request } from 'express';
import { AuthService } from './auth.service';

class ApiKeyStrategyBase extends Strategy {
  constructor(private readonly verify: (apiKey: string, done: Function) => void) {
    super();
  }

  authenticate(req: Request) {
    const apiKey = req.headers['x-api-key'] as string;
    if (!apiKey) {
      return this.fail('Missing API key', 401);
    }
    this.verify(apiKey, (err: any, user: any) => {
      if (err) return this.error(err);
      if (!user) return this.fail('Invalid API key', 401);
      this.success(user);
    });
  }
}

@Injectable()
export class ApiKeyStrategy extends PassportStrategy(
  ApiKeyStrategyBase as any,
  'api-key',
) {
  constructor(private readonly authService: AuthService) {
    super(async (apiKey: string, done: Function) => {
      try {
        const user = await this.authService.validateApiKey(apiKey);
        done(null, {
          userId: user.id,
          email: user.email,
          role: user.role,
          orgId: user.orgId,
        });
      } catch {
        done(null, false);
      }
    });
  }
}
