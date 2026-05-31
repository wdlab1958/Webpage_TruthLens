import { Module, NestModule, MiddlewareConsumer } from '@nestjs/common';
import { createProxyMiddleware } from 'http-proxy-middleware';

@Module({})
export class HistoryModule implements NestModule {
  configure(consumer: MiddlewareConsumer) {
    const aiCoreUrl = process.env.AI_CORE_URL || 'http://localhost:8200';

    const paths = [
      { route: 'api/v1/detect/history', rewrite: '^/api/v1/detect/history', target: '/ai/detect/history' },
      { route: 'api/v1/detect/history/*', rewrite: '^/api/v1/detect/history', target: '/ai/detect/history' },
      { route: 'api/v1/detect/analytics', rewrite: '^/api/v1/detect/analytics', target: '/ai/detect/analytics' },
      { route: 'api/v1/usage/stats', rewrite: '^/api/v1/usage', target: '/ai/usage' },
    ];

    for (const { route, rewrite, target } of paths) {
      consumer
        .apply(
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
