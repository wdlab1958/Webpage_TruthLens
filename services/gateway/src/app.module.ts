import { Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { ThrottlerModule, ThrottlerGuard } from '@nestjs/throttler';
import { APP_GUARD } from '@nestjs/core';
import { AuthModule } from './auth/auth.module';
import { UsersModule } from './users/users.module';
import { ProxyModule } from './proxy/proxy.module';
import { UsageModule } from './usage/usage.module';
import { OrganizationsModule } from './organizations/organizations.module';
import { OllamaModule } from './ollama/ollama.module';
import { HistoryModule } from './history/history.module';
import { HealthController } from './health/health.controller';
import { requireEnv } from './config/secrets';

@Module({
  imports: [
    TypeOrmModule.forRoot({
      type: 'postgres',
      host: process.env.DB_HOST || 'localhost',
      port: parseInt(process.env.DB_PORT || '5433'),
      username: process.env.DB_USER || 'truthlens',
      // 2026-11-26: no default database password — DB_PASSWORD must be provided (docs/INSTALL.md)
      password: requireEnv('DB_PASSWORD'),
      database: process.env.DB_NAME || 'truthlens',
      autoLoadEntities: true,
      synchronize: false,
      retryAttempts: 5,
      retryDelay: 3000,
    }),
    ThrottlerModule.forRoot([
      { name: 'short', ttl: 1000, limit: 60 },
      { name: 'medium', ttl: 60000, limit: 1000 },
      { name: 'long', ttl: 3600000, limit: 10000 },
    ]),
    AuthModule,
    UsersModule,
    ProxyModule,
    UsageModule,
    OrganizationsModule,
    OllamaModule,
    HistoryModule,
  ],
  controllers: [HealthController],
  providers: [
    { provide: APP_GUARD, useClass: ThrottlerGuard },
  ],
})
export class AppModule {}
