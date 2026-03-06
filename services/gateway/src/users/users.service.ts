import { Injectable, ConflictException, NotFoundException } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import * as bcrypt from 'bcrypt';
import { v4 as uuidv4 } from 'uuid';
import { User } from './user.entity';

@Injectable()
export class UsersService {
  constructor(
    @InjectRepository(User)
    private readonly usersRepo: Repository<User>,
  ) {}

  async findByEmail(email: string): Promise<User | null> {
    return this.usersRepo.findOne({ where: { email } });
  }

  async findById(id: string): Promise<User | null> {
    return this.usersRepo.findOne({ where: { id } });
  }

  async findByApiKey(apiKey: string): Promise<User | null> {
    return this.usersRepo.findOne({ where: { apiKey } });
  }

  async create(data: {
    email: string;
    password: string;
    name: string;
    orgId?: string;
    role?: 'ADMIN' | 'ANALYST' | 'VIEWER';
  }): Promise<User> {
    const existing = await this.findByEmail(data.email);
    if (existing) {
      throw new ConflictException('Email already registered');
    }

    const passwordHash = await bcrypt.hash(data.password, 12);
    const apiKey = `tl_${uuidv4().replace(/-/g, '')}`;

    const user = this.usersRepo.create({
      email: data.email,
      passwordHash,
      name: data.name,
      orgId: data.orgId || '00000000-0000-0000-0000-000000000001',
      role: data.role || 'VIEWER',
      apiKey,
    });

    return this.usersRepo.save(user);
  }

  async validatePassword(user: User, password: string): Promise<boolean> {
    return bcrypt.compare(password, user.passwordHash);
  }

  async verifyEmail(userId: string): Promise<void> {
    await this.usersRepo.update(userId, { emailVerified: true });
  }

  async regenerateApiKey(userId: string): Promise<string> {
    const apiKey = `tl_${uuidv4().replace(/-/g, '')}`;
    await this.usersRepo.update(userId, { apiKey });
    return apiKey;
  }

  async listUsers(orgId: string): Promise<User[]> {
    return this.usersRepo.find({ where: { orgId } });
  }

  async updateRole(userId: string, role: 'ADMIN' | 'ANALYST' | 'VIEWER'): Promise<void> {
    const user = await this.findById(userId);
    if (!user) throw new NotFoundException('User not found');
    await this.usersRepo.update(userId, { role });
  }

  async updateUser(
    userId: string,
    data: { name?: string; email?: string; role?: 'ADMIN' | 'ANALYST' | 'VIEWER'; isActive?: boolean },
  ): Promise<User> {
    const user = await this.findById(userId);
    if (!user) throw new NotFoundException('User not found');

    if (data.email && data.email !== user.email) {
      const existing = await this.findByEmail(data.email);
      if (existing) throw new ConflictException('Email already registered');
    }

    const updateData: Partial<User> = {};
    if (data.name !== undefined) updateData.name = data.name;
    if (data.email !== undefined) updateData.email = data.email;
    if (data.role !== undefined) updateData.role = data.role;
    if (data.isActive !== undefined) updateData.isActive = data.isActive;

    await this.usersRepo.update(userId, updateData);
    return this.findById(userId) as Promise<User>;
  }

  async deleteUser(userId: string): Promise<void> {
    const user = await this.findById(userId);
    if (!user) throw new NotFoundException('User not found');
    await this.usersRepo.remove(user);
  }

  async resetPassword(userId: string, newPassword: string): Promise<void> {
    const user = await this.findById(userId);
    if (!user) throw new NotFoundException('User not found');
    const passwordHash = await bcrypt.hash(newPassword, 12);
    await this.usersRepo.update(userId, { passwordHash });
  }
}
