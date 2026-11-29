-- ==============================================================================
-- EduShield AI — Complete Supabase PostgreSQL Schema & Security Policies
-- Project: EduShield AI Student Dropout Predictor & Data Cleaning Studio
-- Supabase Project URL: https://wwkbiqghvjwftgnlxigo.supabase.co
-- ==============================================================================

-- Enable UUID extension if not already enabled
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ------------------------------------------------------------------------------
-- 1. Table: user_profiles (Institutional Faculty & Retention Officer Sessions)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.user_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(50) UNIQUE NOT NULL,
    full_name VARCHAR(150) NOT NULL DEFAULT 'Faculty Member',
    role VARCHAR(80) NOT NULL DEFAULT 'Retention Office',
    department VARCHAR(100) DEFAULT 'Student Affairs',
    last_login_at TIMESTAMPTZ DEFAULT now(),
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

-- Seed initial faculty profile for FAC-2026
INSERT INTO public.user_profiles (user_id, full_name, role, department)
VALUES ('FAC-2026', 'Faculty Advisor', 'Retention Office', 'Student Retention & Academic Success')
ON CONFLICT (user_id) DO UPDATE 
SET last_login_at = now(), updated_at = now();

-- ------------------------------------------------------------------------------
-- 2. Table: dataset_uploads (Metadata & KPI summaries for uploaded CSV cohorts)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.dataset_uploads (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    filename VARCHAR(255) NOT NULL,
    uploaded_by VARCHAR(50) DEFAULT 'FAC-2026',
    imputation_method VARCHAR(50) NOT NULL DEFAULT 'cohort_median',
    dedup_mode VARCHAR(50) NOT NULL DEFAULT 'smart',
    raw_rows_count INT NOT NULL DEFAULT 0,
    clean_rows_count INT NOT NULL DEFAULT 0,
    duplicates_removed_count INT NOT NULL DEFAULT 0,
    scales_converted_count INT NOT NULL DEFAULT 0,
    cells_imputed_count INT NOT NULL DEFAULT 0,
    fee_fixes_count INT NOT NULL DEFAULT 0,
    high_risk_count INT NOT NULL DEFAULT 0,
    medium_risk_count INT NOT NULL DEFAULT 0,
    low_risk_count INT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- ------------------------------------------------------------------------------
-- 3. Table: student_records (Cleaned, Normalized & ML Dropout Risk Scored Cohort)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.student_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    upload_id UUID REFERENCES public.dataset_uploads(id) ON DELETE CASCADE,
    student_id VARCHAR(50) NOT NULL,
    student_name VARCHAR(150) NOT NULL,
    grade_level VARCHAR(50) NOT NULL,
    attendance_pct NUMERIC(6, 2) DEFAULT 0.0,
    marks_pct NUMERIC(6, 2) DEFAULT 0.0,
    gpa4 NUMERIC(4, 2) DEFAULT 0.0,
    letter_grade VARCHAR(10) DEFAULT 'N/A',
    detected_scale VARCHAR(50) DEFAULT 'Standard',
    fee_due NUMERIC(12, 2) DEFAULT 0.0,
    fee_status VARCHAR(30) DEFAULT 'Paid',
    attendance_imputed BOOLEAN DEFAULT false,
    marks_imputed BOOLEAN DEFAULT false,
    fee_imputed BOOLEAN DEFAULT false,
    dropout_probability_pct NUMERIC(5, 2) NOT NULL DEFAULT 0.0,
    risk_tier VARCHAR(20) NOT NULL DEFAULT 'Low Risk', -- 'High Risk', 'Medium Risk', 'Low Risk'
    primary_driver TEXT,
    lineage JSONB DEFAULT '{}'::jsonb,
    is_manual_entry BOOLEAN DEFAULT false,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

-- ------------------------------------------------------------------------------
-- 4. Table: student_interventions (Advisor notes & retention triage actions)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.student_interventions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    student_record_id UUID REFERENCES public.student_records(id) ON DELETE SET NULL,
    student_id VARCHAR(50) NOT NULL,
    student_name VARCHAR(150),
    advisor_id VARCHAR(50) NOT NULL DEFAULT 'FAC-2026',
    action_type VARCHAR(80) NOT NULL, -- 'Academic Tutoring', 'Fee Scholarship', 'Attendance Counseling', 'Parent Outreach', 'Mentorship'
    notes TEXT NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'Pending', -- 'Pending', 'In Progress', 'Resolved', 'Dismissed'
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

-- ------------------------------------------------------------------------------
-- 5. Table: cleaning_audit_logs (Detailed audit logs per cleaning step)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.cleaning_audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    upload_id UUID REFERENCES public.dataset_uploads(id) ON DELETE CASCADE,
    stage VARCHAR(60) NOT NULL, -- 'Deduplication', 'GradingScale', 'Imputation', 'FeeReconciliation'
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- ------------------------------------------------------------------------------
-- Performance Indexes
-- ------------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_student_records_student_id ON public.student_records(student_id);
CREATE INDEX IF NOT EXISTS idx_student_records_risk_tier ON public.student_records(risk_tier);
CREATE INDEX IF NOT EXISTS idx_student_records_grade_level ON public.student_records(grade_level);
CREATE INDEX IF NOT EXISTS idx_student_records_upload_id ON public.student_records(upload_id);
CREATE INDEX IF NOT EXISTS idx_student_records_created_at ON public.student_records(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_dataset_uploads_created_at ON public.dataset_uploads(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_interventions_student_id ON public.student_interventions(student_id);
CREATE INDEX IF NOT EXISTS idx_interventions_created_at ON public.student_interventions(created_at DESC);

-- ------------------------------------------------------------------------------
-- Row Level Security (RLS) Setup
-- ------------------------------------------------------------------------------
ALTER TABLE public.user_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.dataset_uploads ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_interventions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.cleaning_audit_logs ENABLE ROW LEVEL SECURITY;

-- Clean existing policies if rerun
DROP POLICY IF EXISTS "Allow anon read user_profiles" ON public.user_profiles;
DROP POLICY IF EXISTS "Allow anon insert user_profiles" ON public.user_profiles;
DROP POLICY IF EXISTS "Allow anon update user_profiles" ON public.user_profiles;

DROP POLICY IF EXISTS "Allow anon read dataset_uploads" ON public.dataset_uploads;
DROP POLICY IF EXISTS "Allow anon insert dataset_uploads" ON public.dataset_uploads;
DROP POLICY IF EXISTS "Allow anon delete dataset_uploads" ON public.dataset_uploads;

DROP POLICY IF EXISTS "Allow anon read student_records" ON public.student_records;
DROP POLICY IF EXISTS "Allow anon insert student_records" ON public.student_records;
DROP POLICY IF EXISTS "Allow anon update student_records" ON public.student_records;
DROP POLICY IF EXISTS "Allow anon delete student_records" ON public.student_records;

DROP POLICY IF EXISTS "Allow anon read student_interventions" ON public.student_interventions;
DROP POLICY IF EXISTS "Allow anon insert student_interventions" ON public.student_interventions;
DROP POLICY IF EXISTS "Allow anon update student_interventions" ON public.student_interventions;

DROP POLICY IF EXISTS "Allow anon read cleaning_audit_logs" ON public.cleaning_audit_logs;
DROP POLICY IF EXISTS "Allow anon insert cleaning_audit_logs" ON public.cleaning_audit_logs;

-- Policies for user_profiles
CREATE POLICY "Allow anon read user_profiles" ON public.user_profiles FOR SELECT TO anon, authenticated USING (true);
CREATE POLICY "Allow anon insert user_profiles" ON public.user_profiles FOR INSERT TO anon, authenticated WITH CHECK (true);
CREATE POLICY "Allow anon update user_profiles" ON public.user_profiles FOR UPDATE TO anon, authenticated USING (true);

-- Policies for dataset_uploads
CREATE POLICY "Allow anon read dataset_uploads" ON public.dataset_uploads FOR SELECT TO anon, authenticated USING (true);
CREATE POLICY "Allow anon insert dataset_uploads" ON public.dataset_uploads FOR INSERT TO anon, authenticated WITH CHECK (true);
CREATE POLICY "Allow anon delete dataset_uploads" ON public.dataset_uploads FOR DELETE TO anon, authenticated USING (true);

-- Policies for student_records
CREATE POLICY "Allow anon read student_records" ON public.student_records FOR SELECT TO anon, authenticated USING (true);
CREATE POLICY "Allow anon insert student_records" ON public.student_records FOR INSERT TO anon, authenticated WITH CHECK (true);
CREATE POLICY "Allow anon update student_records" ON public.student_records FOR UPDATE TO anon, authenticated USING (true);
CREATE POLICY "Allow anon delete student_records" ON public.student_records FOR DELETE TO anon, authenticated USING (true);

-- Policies for student_interventions
CREATE POLICY "Allow anon read student_interventions" ON public.student_interventions FOR SELECT TO anon, authenticated USING (true);
CREATE POLICY "Allow anon insert student_interventions" ON public.student_interventions FOR INSERT TO anon, authenticated WITH CHECK (true);
CREATE POLICY "Allow anon update student_interventions" ON public.student_interventions FOR UPDATE TO anon, authenticated USING (true);

-- Policies for cleaning_audit_logs
CREATE POLICY "Allow anon read cleaning_audit_logs" ON public.cleaning_audit_logs FOR SELECT TO anon, authenticated USING (true);
CREATE POLICY "Allow anon insert cleaning_audit_logs" ON public.cleaning_audit_logs FOR INSERT TO anon, authenticated WITH CHECK (true);

-- ------------------------------------------------------------------------------
-- Role Privileges (Required for PostgREST & Supabase Anon Key)
-- ------------------------------------------------------------------------------
GRANT USAGE ON SCHEMA public TO anon, authenticated, service_role;
GRANT ALL ON ALL TABLES IN SCHEMA public TO anon, authenticated, service_role;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO anon, authenticated, service_role;
GRANT ALL ON ALL ROUTINES IN SCHEMA public TO anon, authenticated, service_role;

ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO anon, authenticated, service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO anon, authenticated, service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON ROUTINES TO anon, authenticated, service_role;
