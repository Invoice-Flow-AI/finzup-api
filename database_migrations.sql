-- Database Migration Script for Finzup API
-- Run this in your Supabase SQL Editor

-- ========== API KEYS TABLE ==========
CREATE TABLE IF NOT EXISTS public.api_keys (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    key_hash TEXT NOT NULL,
    key_preview TEXT,
    permissions TEXT[] DEFAULT '{}',
    expires_at TIMESTAMPTZ,
    is_active BOOLEAN DEFAULT true,
    created_date TIMESTAMPTZ DEFAULT NOW(),
    updated_date TIMESTAMPTZ DEFAULT NOW(),
    last_used TIMESTAMPTZ,
    user_id UUID REFERENCES public.users(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Create index for faster queries
CREATE INDEX IF NOT EXISTS idx_api_keys_user_id ON public.api_keys(user_id);
CREATE INDEX IF NOT EXISTS idx_api_keys_is_active ON public.api_keys(is_active);
CREATE INDEX IF NOT EXISTS idx_api_keys_created_date ON public.api_keys(created_date DESC);

-- Enable Row Level Security (RLS)
ALTER TABLE public.api_keys ENABLE ROW LEVEL SECURITY;

-- Create policy to allow all operations (adjust based on your security needs)
CREATE POLICY "Allow all operations on api_keys" ON public.api_keys
    FOR ALL USING (true) WITH CHECK (true);

-- ========== INVOICES TABLE ==========
CREATE TABLE IF NOT EXISTS public.invoices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    invoice_number TEXT,
    vendor_name TEXT,
    vendor_address TEXT,
    invoice_date TEXT,
    due_date TEXT,
    total_amount NUMERIC(10, 2) DEFAULT 0,
    tax_amount NUMERIC(10, 2) DEFAULT 0,
    subtotal NUMERIC(10, 2) DEFAULT 0,
    currency TEXT DEFAULT 'ILS',
    line_items JSONB DEFAULT '[]'::jsonb,
    status TEXT DEFAULT 'extracted',
    is_approved BOOLEAN DEFAULT false,
    approved_at TIMESTAMPTZ,
    file_url TEXT,
    file_name TEXT,
    file_type TEXT,
    created_date TIMESTAMPTZ DEFAULT NOW(),
    updated_date TIMESTAMPTZ DEFAULT NOW(),
    edi_exported BOOLEAN DEFAULT false,
    edi_export_date TIMESTAMPTZ,
    custom_fields JSONB DEFAULT '{}'::jsonb,
    user_id UUID REFERENCES public.users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Create indexes for faster queries
CREATE INDEX IF NOT EXISTS idx_invoices_user_id ON public.invoices(user_id);
CREATE INDEX IF NOT EXISTS idx_invoices_status ON public.invoices(status);
CREATE INDEX IF NOT EXISTS idx_invoices_is_approved ON public.invoices(is_approved);
CREATE INDEX IF NOT EXISTS idx_invoices_created_date ON public.invoices(created_date DESC);
CREATE INDEX IF NOT EXISTS idx_invoices_invoice_number ON public.invoices(invoice_number);

-- Enable Row Level Security (RLS)
ALTER TABLE public.invoices ENABLE ROW LEVEL SECURITY;

-- Create policy to allow all operations (adjust based on your security needs)
CREATE POLICY "Allow all operations on invoices" ON public.invoices
    FOR ALL USING (true) WITH CHECK (true);

-- ========== USERS TABLE (if it doesn't exist) ==========
-- Check if users table exists, if not create it
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_tables WHERE schemaname = 'public' AND tablename = 'users') THEN
        CREATE TABLE public.users (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            email TEXT UNIQUE NOT NULL,
            hashed_password TEXT NOT NULL,
            full_name TEXT,
            is_active BOOLEAN DEFAULT true,
            is_superuser BOOLEAN DEFAULT false,
            api_key TEXT,
            api_key_created_at TIMESTAMPTZ,
            api_key_last_used TIMESTAMPTZ,
            department TEXT,
            phone TEXT,
            created_at TIMESTAMPTZ DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW()
        );

        -- Create indexes
        CREATE INDEX IF NOT EXISTS idx_users_email ON public.users(email);
        CREATE INDEX IF NOT EXISTS idx_users_is_active ON public.users(is_active);

        -- Enable RLS
        ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;

        -- Create policy
        CREATE POLICY "Allow all operations on users" ON public.users
            FOR ALL USING (true) WITH CHECK (true);
    END IF;
END $$;

-- ========== AUDIT LOGS TABLE (if it doesn't exist) ==========
-- Check if audit_logs table exists, if not create it
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_tables WHERE schemaname = 'public' AND tablename = 'audit_logs') THEN
        CREATE TABLE public.audit_logs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID REFERENCES public.users(id) ON DELETE SET NULL,
            api_key TEXT,
            file_name TEXT NOT NULL,
            file_size INTEGER,
            num_pages INTEGER,
            tokens_used INTEGER,
            status TEXT,
            created_at TIMESTAMPTZ DEFAULT NOW(),
            input_data JSONB,
            output_data JSONB,
            error_message TEXT
        );

        -- Create indexes
        CREATE INDEX IF NOT EXISTS idx_audit_logs_user_id ON public.audit_logs(user_id);
        CREATE INDEX IF NOT EXISTS idx_audit_logs_created_at ON public.audit_logs(created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_audit_logs_status ON public.audit_logs(status);

        -- Enable RLS
        ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;

        -- Create policy
        CREATE POLICY "Allow all operations on audit_logs" ON public.audit_logs
            FOR ALL USING (true) WITH CHECK (true);
    END IF;
END $$;

-- ========== GRANT PERMISSIONS ==========
-- Grant necessary permissions (adjust based on your setup)
GRANT ALL ON public.api_keys TO authenticated;
GRANT ALL ON public.invoices TO authenticated;
GRANT ALL ON public.users TO authenticated;
GRANT ALL ON public.audit_logs TO authenticated;

