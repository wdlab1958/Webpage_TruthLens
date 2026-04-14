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
    const aiCoreUrl = process.env.AI_CORE_URL || 'http://localhost:8200';
    const ainexUrl = process.env.AINEX_URL || 'http://localhost:8001';

    const aiPaths = [
      { route: 'api/v1/adag/*',     rewrite: '^/api/v1/adag'     , target: '/ai/adag'     },
      { route: 'api/v1/agents/*',   rewrite: '^/api/v1/agents'   , target: '/ai/agents'   },
      { route: 'api/v1/autogen/*',  rewrite: '^/api/v1/autogen'  , target: '/ai/autogen'  },
      { route: 'api/v1/debate/*',   rewrite: '^/api/v1/debate'   , target: '/ai/debate'   },
      { route: 'api/v1/pipeline/*', rewrite: '^/api/v1/pipeline' , target: '/ai/pipeline' },
      { route: 'api/v1/multi-agent/*', rewrite: '^/api/v1/multi-agent', target: '/ai/multi-agent' },
      { route: 'api/v1/ai/ontology/*', rewrite: '^/api/v1/ai/ontology', target: '/ai/ontology' },
      { route: 'api/v1/report/*',   rewrite: '^/api/v1/report'   , target: '/report'      },
    ];

    for (const { route, rewrite, target } of aiPaths) {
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

    // ── AiNex Consulting Platform (port 8001) ──────────────────
    // AiNex security API: /api/v1/ainex/security/* → /api/security/*
    consumer
      .apply(
        createProxyMiddleware({
          target: ainexUrl,
          changeOrigin: true,
          pathRewrite: { '^/api/v1/ainex/security': '/api/security' },
        }),
      )
      .forRoutes('api/v1/ainex/security/*');

    // AiNex all other APIs: /api/v1/ainex/* → /api/v1/*
    const ainexApiPaths = [
      { route: 'api/v1/ainex/framework/*',           rewrite: '^/api/v1/ainex/framework',           target: '/api/v1/framework'           },
      { route: 'api/v1/ainex/multi-agent/*',          rewrite: '^/api/v1/ainex/multi-agent',          target: '/api/v1/multi-agent'          },
      { route: 'api/v1/ainex/advanced-frameworks/*',  rewrite: '^/api/v1/ainex/advanced-frameworks',  target: '/api/v1/advanced-frameworks'  },
    ];

    for (const { route, rewrite, target } of ainexApiPaths) {
      consumer
        .apply(
          createProxyMiddleware({
            target: ainexUrl,
            changeOrigin: true,
            pathRewrite: { [rewrite]: target },
          }),
        )
        .forRoutes(route);
    }

    // AiNex core API catch-all: /api/v1/ainex/* → /api/v1/*
    consumer
      .apply(
        createProxyMiddleware({
          target: ainexUrl,
          changeOrigin: true,
          pathRewrite: { '^/api/v1/ainex': '/api/v1' },
        }),
      )
      .forRoutes('api/v1/ainex/*');

    // AiNex frontend (Jinja2 templates + static assets)
    consumer
      .apply(
        createProxyMiddleware({
          target: ainexUrl,
          changeOrigin: true,
          pathRewrite: { '^/ainex/static': '/static', '^/ainex': '/' },
        }),
      )
      .forRoutes('ainex', 'ainex/*');
  }
}
