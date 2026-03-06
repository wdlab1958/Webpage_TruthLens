import { Injectable, OnModuleInit } from '@nestjs/common';
import { createHash } from 'crypto';

interface CacheEntry {
  data: any;
  expiresAt: number;
}

@Injectable()
export class CacheService implements OnModuleInit {
  private cache = new Map<string, CacheEntry>();
  private readonly DEFAULT_TTL = 3600000; // 1 hour

  async onModuleInit() {
    // Periodic cleanup every 5 minutes
    setInterval(() => this.cleanup(), 300000);
  }

  computeFileHash(buffer: Buffer): string {
    return createHash('sha256').update(buffer).digest('hex');
  }

  async get(key: string): Promise<any | null> {
    const entry = this.cache.get(key);
    if (!entry) return null;
    if (Date.now() > entry.expiresAt) {
      this.cache.delete(key);
      return null;
    }
    return entry.data;
  }

  async set(key: string, data: any, ttlMs?: number): Promise<void> {
    this.cache.set(key, {
      data,
      expiresAt: Date.now() + (ttlMs || this.DEFAULT_TTL),
    });
  }

  async getDuplicateResult(fileHash: string): Promise<any | null> {
    return this.get(`file:${fileHash}`);
  }

  async setDuplicateResult(fileHash: string, result: any): Promise<void> {
    await this.set(`file:${fileHash}`, result, 86400000); // 24h cache
  }

  async getResponseCache(endpoint: string, params: string): Promise<any | null> {
    return this.get(`resp:${endpoint}:${params}`);
  }

  async setResponseCache(endpoint: string, params: string, data: any): Promise<void> {
    await this.set(`resp:${endpoint}:${params}`, data, 300000); // 5min
  }

  private cleanup(): void {
    const now = Date.now();
    for (const [key, entry] of this.cache.entries()) {
      if (now > entry.expiresAt) {
        this.cache.delete(key);
      }
    }
  }
}
