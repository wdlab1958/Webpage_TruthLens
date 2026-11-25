import { Module } from '@nestjs/common';
import { JwtModule } from '@nestjs/jwt';
import { PassportModule } from '@nestjs/passport';
import { UsersModule } from '../users/users.module';
import { AuthService } from './auth.service';
import { AuthController } from './auth.controller';
import { JwtStrategy } from './jwt.strategy';
import { ApiKeyStrategy } from './api-key.strategy';
import { EmailVerificationService } from './email-verification.service';
import { getJwtSecret } from '../config/secrets';

@Module({
  imports: [
    UsersModule,
    PassportModule,
    JwtModule.registerAsync({
      // resolved at bootstrap: a missing/weak JWT_SECRET aborts start-up (no default secret)
      useFactory: () => ({ secret: getJwtSecret(), signOptions: { expiresIn: '24h' } }),
    }),
  ],
  providers: [AuthService, JwtStrategy, ApiKeyStrategy, EmailVerificationService],
  controllers: [AuthController],
  exports: [AuthService],
})
export class AuthModule {}
