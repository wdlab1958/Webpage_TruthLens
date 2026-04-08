import { Injectable, BadRequestException } from '@nestjs/common';
import { UsersService } from '../users/users.service';

interface VerificationCode {
  code: string;
  email: string;
  expiresAt: number;
  attempts: number;
}

@Injectable()
export class EmailVerificationService {
  private readonly codes = new Map<string, VerificationCode>();
  private readonly MAX_ATTEMPTS = 5;
  private readonly CODE_TTL_MS = 10 * 60 * 1000; // 10 minutes

  constructor(private readonly usersService: UsersService) {}

  async requestCode(email: string): Promise<{ message: string }> {
    const code = this.generateCode();
    const entry: VerificationCode = {
      code,
      email,
      expiresAt: Date.now() + this.CODE_TTL_MS,
      attempts: 0,
    };

    this.codes.set(email, entry);
    this.cleanupExpired();

    // In production, use Nodemailer/SendGrid to send the code
    // For dev mode, log the code
    const useMailer = process.env.SMTP_HOST && process.env.SMTP_HOST !== '';
    if (useMailer) {
      await this.sendEmail(email, code);
    } else {
      console.log(`[DEV] Email verification code for ${email}: ${code}`);
    }

    return { message: 'Verification code sent' };
  }

  async verifyCode(email: string, code: string): Promise<{ verified: boolean }> {
    const entry = this.codes.get(email);

    if (!entry) {
      throw new BadRequestException('No verification code found. Request a new code.');
    }

    if (Date.now() > entry.expiresAt) {
      this.codes.delete(email);
      throw new BadRequestException('Verification code expired. Request a new code.');
    }

    entry.attempts++;
    if (entry.attempts > this.MAX_ATTEMPTS) {
      this.codes.delete(email);
      throw new BadRequestException('Too many attempts. Request a new code.');
    }

    if (entry.code !== code) {
      throw new BadRequestException('Invalid verification code');
    }

    this.codes.delete(email);

    const user = await this.usersService.findByEmail(email);
    if (user) {
      await this.usersService.verifyEmail(user.id);
    }

    return { verified: true };
  }

  private generateCode(): string {
    return Math.floor(100000 + Math.random() * 900000).toString();
  }

  private async sendEmail(email: string, code: string): Promise<void> {
    try {
      const nodemailer = await import('nodemailer');
      const transporter = nodemailer.createTransport({
        host: process.env.SMTP_HOST,
        port: parseInt(process.env.SMTP_PORT || '587'),
        secure: process.env.SMTP_SECURE === 'true',
        auth: {
          user: process.env.SMTP_USER,
          pass: process.env.SMTP_PASS,
        },
      });

      await transporter.sendMail({
        from: process.env.SMTP_FROM || 'noreply@truthlens.ai',
        to: email,
        subject: 'TruthLens - Email Verification Code',
        html: `
          <div style="font-family: Arial, sans-serif; max-width: 480px; margin: 0 auto; padding: 24px;">
            <h2 style="color: #2563EB;">TruthLens Email Verification</h2>
            <p>Your verification code is:</p>
            <div style="background: #F3F4F6; padding: 16px; border-radius: 8px; text-align: center; margin: 16px 0;">
              <span style="font-size: 32px; font-weight: bold; letter-spacing: 8px; color: #1F2937;">${code}</span>
            </div>
            <p style="color: #6B7280; font-size: 14px;">This code expires in 10 minutes.</p>
            <hr style="border: none; border-top: 1px solid #E5E7EB; margin: 16px 0;" />
            <p style="color: #9CA3AF; font-size: 12px;">If you did not request this code, please ignore this email.</p>
          </div>
        `,
      });

      console.log(`[MAIL] Verification code sent to ${email}`);
    } catch (error) {
      console.error(`[MAIL] Failed to send email to ${email}:`, error);
      console.log(`[MAIL-FALLBACK] Verification code for ${email}: ${code}`);
    }
  }

  private cleanupExpired(): void {
    const now = Date.now();
    for (const [key, entry] of this.codes.entries()) {
      if (now > entry.expiresAt) {
        this.codes.delete(key);
      }
    }
  }
}
