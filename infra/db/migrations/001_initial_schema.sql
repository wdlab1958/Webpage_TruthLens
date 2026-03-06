-- ============================================
-- TruthLens Rev2.0 - Initial Database Schema
-- PostgreSQL 16
-- ============================================

-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ============================================
-- Auto-update timestamp trigger
-- ============================================
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- ============================================
-- Organizations
-- ============================================
CREATE TABLE IF NOT EXISTS organizations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    tier VARCHAR(50) DEFAULT 'TRIAL' CHECK (tier IN ('ENTERPRISE', 'STANDARD', 'TRIAL')),
    monthly_quota INTEGER DEFAULT 100,
    used_quota INTEGER DEFAULT 0,
    contract_start DATE,
    contract_end DATE,
    ip_whitelist TEXT[] DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    deleted_at TIMESTAMPTZ
);

CREATE TRIGGER update_organizations_updated_at
    BEFORE UPDATE ON organizations
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- ============================================
-- Users
-- ============================================
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) UNIQUE NOT NULL,
    name VARCHAR(255) NOT NULL,
    organization_id UUID REFERENCES organizations(id),
    role VARCHAR(50) DEFAULT 'VIEWER' CHECK (role IN ('ADMIN', 'ANALYST', 'VIEWER')),
    api_key_hash VARCHAR(255),
    api_key_expires_at TIMESTAMPTZ,
    status VARCHAR(50) DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'SUSPENDED', 'DELETED')),
    last_login_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    deleted_at TIMESTAMPTZ
);

CREATE INDEX idx_users_email ON users(email);
CREATE INDEX idx_users_organization_id ON users(organization_id);
CREATE INDEX idx_users_status ON users(status);

CREATE TRIGGER update_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- ============================================
-- Analysis Jobs
-- ============================================
CREATE TABLE IF NOT EXISTS analysis_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    file_hash VARCHAR(64) NOT NULL,
    file_name VARCHAR(500) NOT NULL,
    file_size BIGINT,
    file_type VARCHAR(50) CHECK (file_type IN ('VIDEO', 'IMAGE', 'AUDIO', 'TEXT', 'URL', 'STREAM')),
    storage_path VARCHAR(1000),
    status VARCHAR(50) DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'PROCESSING', 'DONE', 'FAILED', 'CANCELLED')),
    verdict VARCHAR(50) CHECK (verdict IN ('REAL', 'FAKE', 'UNCERTAIN')),
    confidence_score FLOAT,
    processing_time_ms INTEGER,
    model_version VARCHAR(100),
    options JSONB DEFAULT '{}',
    error_message TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    deleted_at TIMESTAMPTZ
);

CREATE INDEX idx_analysis_jobs_file_hash ON analysis_jobs(file_hash);
CREATE INDEX idx_analysis_jobs_user_id ON analysis_jobs(user_id);
CREATE INDEX idx_analysis_jobs_status ON analysis_jobs(status);
CREATE INDEX idx_analysis_jobs_verdict ON analysis_jobs(verdict);
CREATE INDEX idx_analysis_jobs_created_at ON analysis_jobs(created_at);

CREATE TRIGGER update_analysis_jobs_updated_at
    BEFORE UPDATE ON analysis_jobs
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- ============================================
-- Analysis Results (per-modality)
-- ============================================
CREATE TABLE IF NOT EXISTS analysis_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id UUID REFERENCES analysis_jobs(id) ON DELETE CASCADE,
    modality VARCHAR(50) NOT NULL,
    score FLOAT NOT NULL,
    verdict VARCHAR(50),
    evidence JSONB DEFAULT '{}',
    processing_time_ms INTEGER,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_analysis_results_job_id ON analysis_results(job_id);
CREATE INDEX idx_analysis_results_modality ON analysis_results(modality);

-- ============================================
-- Audit Logs (AI Basic Law Compliance)
-- ============================================
CREATE TABLE IF NOT EXISTS audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id UUID REFERENCES analysis_jobs(id),
    user_id UUID REFERENCES users(id),
    action VARCHAR(100) NOT NULL,
    input_media_hash VARCHAR(64),
    verdict VARCHAR(50),
    confidence FLOAT,
    risk_level VARCHAR(50),
    human_review_required BOOLEAN DEFAULT FALSE,
    legal_hold BOOLEAN DEFAULT FALSE,
    data_retention_until TIMESTAMPTZ,
    model_version VARCHAR(100),
    processing_node VARCHAR(100),
    previous_hash VARCHAR(64),
    record_hash VARCHAR(64),
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_audit_logs_job_id ON audit_logs(job_id);
CREATE INDEX idx_audit_logs_user_id ON audit_logs(user_id);
CREATE INDEX idx_audit_logs_created_at ON audit_logs(created_at);
CREATE INDEX idx_audit_logs_action ON audit_logs(action);

-- ============================================
-- Model Performance Tracking
-- ============================================
CREATE TABLE IF NOT EXISTS model_performance (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    model_name VARCHAR(255) NOT NULL,
    model_version VARCHAR(100),
    dataset VARCHAR(255),
    accuracy FLOAT,
    precision_score FLOAT,
    recall FLOAT,
    f1_score FLOAT,
    roc_auc FLOAT,
    false_positive_rate FLOAT,
    false_negative_rate FLOAT,
    avg_processing_time_ms INTEGER,
    sample_count INTEGER,
    metadata JSONB DEFAULT '{}',
    recorded_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_model_performance_model_name ON model_performance(model_name);
CREATE INDEX idx_model_performance_recorded_at ON model_performance(recorded_at);

-- ============================================
-- Human Feedback
-- ============================================
CREATE TABLE IF NOT EXISTS feedback (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id UUID REFERENCES analysis_jobs(id),
    user_id UUID REFERENCES users(id),
    original_verdict VARCHAR(50),
    corrected_verdict VARCHAR(50) NOT NULL,
    comment TEXT,
    applied_to_model BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_feedback_job_id ON feedback(job_id);

-- ============================================
-- API Usage Tracking
-- ============================================
CREATE TABLE IF NOT EXISTS api_usage (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    organization_id UUID REFERENCES organizations(id),
    endpoint VARCHAR(255) NOT NULL,
    method VARCHAR(10) NOT NULL,
    status_code INTEGER,
    response_time_ms INTEGER,
    request_size BIGINT,
    response_size BIGINT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_api_usage_user_id ON api_usage(user_id);
CREATE INDEX idx_api_usage_organization_id ON api_usage(organization_id);
CREATE INDEX idx_api_usage_created_at ON api_usage(created_at);

-- ============================================
-- Default Data
-- ============================================
INSERT INTO organizations (name, tier, monthly_quota)
VALUES ('Default Organization', 'TRIAL', 100)
ON CONFLICT DO NOTHING;

INSERT INTO users (email, name, role, organization_id)
SELECT 'admin@truthlens.ai', 'System Admin', 'ADMIN', o.id
FROM organizations o WHERE o.name = 'Default Organization'
ON CONFLICT (email) DO NOTHING;
