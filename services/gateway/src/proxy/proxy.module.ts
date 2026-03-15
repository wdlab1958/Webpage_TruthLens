import { Module, NestModule, MiddlewareConsumer } from '@nestjs/common';
import { createProxyMiddleware } from 'http-proxy-middleware';
import { CacheService } from './cache.service';
import { QuotaGuard } from './quota.guard';
import { DetectController } from './detect.controller';
import { OrganizationsModule } from '../organizations/organizations.module';

@Module({
  imports: [OrganizationsModule],
  controllers: [DetectController],
  providers: [CacheService, QuotaGuard],
  exports: [CacheService, QuotaGuard],
})
export class ProxyModule implements NestModule {
  configure(consumer: MiddlewareConsumer) {
    const aiCoreUrl = process.env.AI_CORE_URL || 'http://ai-core:8000';

    // Proxy /api/v1/detect/* to ai-core
    consumer
      .apply(
        createProxyMiddleware({
          target: aiCoreUrl,
          changeOrigin: true,
          pathRewrite: { '^/api/v1/detect': '/ai/detect' },
          timeout: 300000,
        }),
      )
      .forRoutes('api/v1/detect/*');

    // Proxy /api/v1/report/* to ai-core
    consumer
      .apply(
        createProxyMiddleware({
          target: aiCoreUrl,
          changeOrigin: true,
          pathRewrite: { '^/api/v1/report': '/ai/report' },
        }),
      )
      .forRoutes('api/v1/report/*');

    // Proxy /api/v1/mc-fusion/* to ai-core
    consumer
      .apply(
        createProxyMiddleware({
          target: aiCoreUrl,
          changeOrigin: true,
          pathRewrite: { '^/api/v1/mc-fusion': '/ai/mc-fusion' },
          timeout: 600000,
        }),
      )
      .forRoutes('api/v1/mc-fusion/*');

    // Proxy WebSocket connections
    consumer
      .apply(
        createProxyMiddleware({
          target: aiCoreUrl,
          changeOrigin: true,
          ws: true,
          pathRewrite: { '^/api/v1/ws': '/ws' },
        }),
      )
      .forRoutes('api/v1/ws/*');
  }
}
