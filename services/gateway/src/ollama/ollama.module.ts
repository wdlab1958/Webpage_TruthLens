import { Module, NestModule, MiddlewareConsumer } from '@nestjs/common';
import { createProxyMiddleware } from 'http-proxy-middleware';

@Module({})
export class OllamaModule implements NestModule {
  configure(consumer: MiddlewareConsumer) {
    const aiCoreUrl = process.env.AI_CORE_URL || 'http://localhost:8200';

    consumer
      .apply(
        createProxyMiddleware({
          target: aiCoreUrl,
          changeOrigin: true,
          pathRewrite: { '^/api/v1/ollama': '/ai/ollama' },
          timeout: 300000,
        }),
      )
      .forRoutes('api/v1/ollama/*');

    consumer
      .apply(
        createProxyMiddleware({
          target: aiCoreUrl,
          changeOrigin: true,
          pathRewrite: { '^/api/v1/inference': '/ai/inference' },
          timeout: 300000,
        }),
      )
      .forRoutes('api/v1/inference/*');
  }
}
