-- ============================================
-- TruthLens - Gateway Schema Alignment
-- 001_initial_schema.sql 과 NestJS 게이트웨이 TypeORM 엔티티
-- (user.entity.ts / organization.entity.ts / api-usage.entity.ts)
-- 간 컬럼 불일치 해소 (2026-06-10 감사 G-89)
-- ============================================

-- === users: 게이트웨이 인증에 필요한 컬럼 추가 ===
ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash VARCHAR(255) NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS org_id UUID REFERENCES organizations(id);
ALTER TABLE users ADD COLUMN IF NOT EXISTS api_key VARCHAR(255);
ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified BOOLEAN DEFAULT FALSE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE;
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_api_key ON users(api_key);

-- 기존 organization_id 데이터를 org_id 로 이관
UPDATE users SET org_id = organization_id
WHERE org_id IS NULL AND organization_id IS NOT NULL;

-- === organizations: 게이트웨이 플랜/쿼터 모델 컬럼 추가 ===
ALTER TABLE organizations ADD COLUMN IF NOT EXISTS description TEXT;
ALTER TABLE organizations ADD COLUMN IF NOT EXISTS plan VARCHAR(50) DEFAULT 'FREE';
ALTER TABLE organizations ADD COLUMN IF NOT EXISTS monthly_used INTEGER DEFAULT 0;
ALTER TABLE organizations ADD COLUMN IF NOT EXISTS quota_reset_day INTEGER DEFAULT 1;
ALTER TABLE organizations ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE;
ALTER TABLE organizations ADD COLUMN IF NOT EXISTS settings JSONB;

-- === api_usage: 게이트웨이가 사용하는 org_id 컬럼 추가 ===
ALTER TABLE api_usage ADD COLUMN IF NOT EXISTS org_id UUID REFERENCES organizations(id);
UPDATE api_usage SET org_id = organization_id
WHERE org_id IS NULL AND organization_id IS NOT NULL;

-- === 게이트웨이 register 기본 조직 (users.service.ts 의 fallback orgId) ===
INSERT INTO organizations (id, name, tier, plan, monthly_quota)
VALUES ('00000000-0000-0000-0000-000000000001', 'Default Organization', 'TRIAL', 'FREE', 100)
ON CONFLICT (id) DO NOTHING;
