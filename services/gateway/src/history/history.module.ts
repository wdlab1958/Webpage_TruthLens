import { Module, NestModule, MiddlewareConsumer } from '@nestjs/common';
import { createProxyMiddleware } from 'http-proxy-middleware';
import * as jwt from 'jsonwebtoken';
import { Request, Response, NextFunction } from 'express';
import { getJwtSecret } from '../config/secrets';

@Module({})
export class HistoryModule implements NestModule {
  configure(consumer: MiddlewareConsumer) {
    const aiCoreUrl = process.env.AI_CORE_URL || 'http://localhost:8200';
    const jwtSecret = getJwtSecret();

    // 프록시 미들웨어는 Nest 가드보다 먼저 실행되므로 JWT 검증을 직접 수행
    // (검증 없이는 인증 우회 — 2026-06-10 감사 G-91)
    const requireJwt = (req: Request, res: Response, next: NextFunction) => {
      const auth = (req.headers['authorization'] as string) || '';
      const token = auth.startsWith('Bearer ') ? auth.slice(7) : null;
      if (!token) {
        return res
          .status(401)
          .json({ statusCode: 401, message: 'Missing bearer token' });
      }
      try {
        jwt.verify(token, jwtSecret);
        return next();
      } catch {
        return res
          .status(401)
          .json({ statusCode: 401, message: 'Invalid or expired token' });
      }
    };

    const paths = [
      { route: 'api/v1/detect/history', rewrite: '^/api/v1/detect/history', target: '/ai/detect/history' },
      { route: 'api/v1/detect/history/*', rewrite: '^/api/v1/detect/history', target: '/ai/detect/history' },
      { route: 'api/v1/detect/analytics', rewrite: '^/api/v1/detect/analytics', target: '/ai/detect/analytics' },
      { route: 'api/v1/usage/stats', rewrite: '^/api/v1/usage', target: '/ai/usage' },
    ];

    for (const { route, rewrite, target } of paths) {
      consumer
        .apply(
          requireJwt,
          createProxyMiddleware({
            target: aiCoreUrl,
            changeOrigin: true,
            pathRewrite: { [rewrite]: target },
          }),
        )
        .forRoutes(route);
    }
  }
}
