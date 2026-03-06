import { Injectable, NotFoundException, ConflictException } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { Organization } from './organization.entity';

@Injectable()
export class OrganizationsService {
  constructor(
    @InjectRepository(Organization)
    private readonly orgRepo: Repository<Organization>,
  ) {}

  async findById(id: string): Promise<Organization | null> {
    return this.orgRepo.findOne({ where: { id } });
  }

  async findByName(name: string): Promise<Organization | null> {
    return this.orgRepo.findOne({ where: { name } });
  }

  async create(data: { name: string; description?: string; plan?: string }): Promise<Organization> {
    const existing = await this.findByName(data.name);
    if (existing) throw new ConflictException('Organization name already exists');

    const org = this.orgRepo.create({
      name: data.name,
      description: data.description,
      plan: (data.plan as any) || 'FREE',
    });
    return this.orgRepo.save(org);
  }

  async checkQuota(orgId: string): Promise<{ allowed: boolean; remaining: number }> {
    const org = await this.findById(orgId);
    if (!org) throw new NotFoundException('Organization not found');

    const remaining = org.monthlyQuota - org.monthlyUsed;
    return { allowed: remaining > 0, remaining: Math.max(0, remaining) };
  }

  async incrementUsage(orgId: string): Promise<void> {
    await this.orgRepo.increment({ id: orgId }, 'monthlyUsed', 1);
  }

  async resetMonthlyUsage(orgId: string): Promise<void> {
    await this.orgRepo.update(orgId, { monthlyUsed: 0 });
  }

  async updatePlan(orgId: string, plan: string, monthlyQuota: number): Promise<void> {
    const org = await this.findById(orgId);
    if (!org) throw new NotFoundException('Organization not found');
    await this.orgRepo.update(orgId, { plan: plan as any, monthlyQuota });
  }

  async listAll(): Promise<Organization[]> {
    return this.orgRepo.find({ order: { createdAt: 'DESC' } });
  }
}
