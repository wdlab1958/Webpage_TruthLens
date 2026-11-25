import { NestFactory } from '@nestjs/core';
import { ValidationPipe } from '@nestjs/common';
import { SwaggerModule, DocumentBuilder } from '@nestjs/swagger';
import helmet from 'helmet';
import { AppModule } from './app.module';
import { attachTaskWebSocketServer } from './ws/task-ws-server';
import { getJwtSecret, getCorsOrigins } from './config/secrets';

async function bootstrap() {
  // Secure by default (2026-11-26): fail fast on a missing/weak signing secret or wildcard CORS,
  // before any port is opened.
  getJwtSecret();
  const corsOrigins = getCorsOrigins();

  const app = await NestFactory.create(AppModule);

  app.use(helmet());
  app.enableCors({
    origin: corsOrigins,
    credentials: true,
  });

  app.useGlobalPipes(
    new ValidationPipe({
      whitelist: true,
      forbidNonWhitelisted: true,
      transform: true,
    }),
  );

  const config = new DocumentBuilder()
    .setTitle('TruthLens API')
    .setDescription('TruthLens Deepfake Detection API Gateway')
    .setVersion(process.env.npm_package_version || require('../package.json').version)
    .addBearerAuth()
    .addApiKey({ type: 'apiKey', name: 'X-API-Key', in: 'header' }, 'api-key')
    .build();

  const document = SwaggerModule.createDocument(app, config);
  SwaggerModule.setup('api/docs', app, document);

  const port = process.env.GATEWAY_PORT || 7000;
  await app.listen(port);

  // Attach raw WebSocket server for /ws/task/:id (task progress streaming)
  const httpServer = app.getHttpServer();
  attachTaskWebSocketServer(httpServer);

  console.log(`TruthLens Gateway running on port ${port}`);
}

bootstrap();
