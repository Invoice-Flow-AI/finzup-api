# Database Setup Instructions

## Problem
You're getting an error: `Could not find the table 'public.api_keys' in the schema cache`

This means the required database tables don't exist in your Supabase database.

## Solution

### Step 1: Open Supabase SQL Editor

1. Go to your Supabase project dashboard
2. Navigate to **SQL Editor** in the left sidebar
3. Click **New Query**

### Step 2: Run the Migration Script

1. Open the file `database_migrations.sql` in this directory
2. Copy the entire contents
3. Paste it into the Supabase SQL Editor
4. Click **Run** (or press Ctrl+Enter)

### Step 3: Verify Tables Were Created

After running the migration, verify the tables exist:

```sql
SELECT table_name 
FROM information_schema.tables 
WHERE table_schema = 'public' 
AND table_name IN ('api_keys', 'invoices', 'users', 'audit_logs');
```

You should see all 4 tables listed.

## Tables Created

The migration script creates the following tables:

1. **api_keys** - Stores API keys for authentication
2. **invoices** - Stores processed invoices
3. **users** - User accounts (if it doesn't exist)
4. **audit_logs** - Processing logs (if it doesn't exist)

## What the Migration Does

- Creates all required tables with proper columns and data types
- Sets up indexes for better query performance
- Enables Row Level Security (RLS)
- Creates policies to allow operations (you may want to customize these for production)
- Grants necessary permissions

## After Migration

Once the migration is complete:

1. Restart your backend server if it's running
2. Try creating an API key again from the frontend
3. The error should be resolved

## Troubleshooting

If you encounter any errors:

1. **Permission errors**: Make sure you're running the migration as a database admin
2. **Table already exists**: The script uses `CREATE TABLE IF NOT EXISTS`, so it's safe to run multiple times
3. **RLS errors**: If you have issues with Row Level Security, you can temporarily disable it:
   ```sql
   ALTER TABLE public.api_keys DISABLE ROW LEVEL SECURITY;
   ```

## Customization

You may want to customize the RLS policies based on your security requirements. The current setup allows all operations for simplicity, but in production you should restrict access based on user authentication.

