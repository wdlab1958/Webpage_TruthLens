import {
  Entity,
  PrimaryGeneratedColumn,
  Column,
  CreateDateColumn,
  UpdateDateColumn,
  OneToMany,
} from 'typeorm';
import { User } from '../users/user.entity';

@Entity('organizations')
export class Organization {
  @PrimaryGeneratedColumn('uuid')
  id: string;

  @Column({ unique: true })
  name: string;

  @Column({ nullable: true })
  description: string;

  @Column({ type: 'varchar', default: 'FREE' })
  plan: 'FREE' | 'BASIC' | 'PROFESSIONAL' | 'ENTERPRISE';

  @Column({ name: 'monthly_quota', type: 'int', default: 100 })
  monthlyQuota: number;

  @Column({ name: 'monthly_used', type: 'int', default: 0 })
  monthlyUsed: number;

  @Column({ name: 'quota_reset_day', type: 'int', default: 1 })
  quotaResetDay: number;

  @Column({ name: 'is_active', default: true })
  isActive: boolean;

  @Column({ type: 'jsonb', nullable: true })
  settings: Record<string, any>;

  @OneToMany(() => User, (user) => user.organization)
  users: User[];

  @CreateDateColumn({ name: 'created_at' })
  createdAt: Date;

  @UpdateDateColumn({ name: 'updated_at' })
  updatedAt: Date;
}
