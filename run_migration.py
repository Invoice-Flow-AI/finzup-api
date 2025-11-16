#!/usr/bin/env python3
"""
Database Migration Runner for Finzup API
Executes the database_migrations.sql script against Supabase PostgreSQL database.
"""

import os
import sys
from pathlib import Path

# Load environment variables from .env file if it exists
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv is optional

from finzup_api.config import get_settings

try:
    import psycopg2
    from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
except ImportError:
    print("Error: psycopg2 is required to run migrations.")
    print("Please install it with: uv pip install psycopg2-binary")
    sys.exit(1)


def get_db_connection_string():
    """Get database connection string from environment or construct from Supabase URL."""
    # Try to get direct database connection string from environment first
    # This avoids loading Settings which would fail if DATABASE_URL is set but not in the model
    db_url = os.getenv("DATABASE_URL")
    if db_url:
        # Remove query parameters (like ?pgbouncer=true) as psycopg2 doesn't support them
        if '?' in db_url:
            db_url = db_url.split('?')[0]
        return db_url
    
    # If DATABASE_URL is not set, try to construct from Supabase URL
    # Supabase connection string format: postgresql://postgres:[PASSWORD]@[HOST]:5432/postgres
    supabase_url = os.getenv("SUPABASE_URL")
    if not supabase_url:
        # Try loading from settings as fallback
        try:
            settings = get_settings()
            supabase_url = getattr(settings, 'SUPABASE_URL', None)
        except Exception as e:
            pass  # Ignore settings errors, we'll handle it below
        
        if not supabase_url:
            raise ValueError(
                "DATABASE_URL or SUPABASE_URL must be set in environment.\n"
                "Please set it in your .env file or as an environment variable."
            )
    
    # Extract project reference from Supabase URL
    # Format: https://[project-ref].supabase.co
    if ".supabase.co" in supabase_url:
        project_ref = supabase_url.replace("https://", "").replace(".supabase.co", "").split("/")[0]
        db_password = os.getenv("SUPABASE_DB_PASSWORD")
        if not db_password:
            raise ValueError(
                "DATABASE_URL or SUPABASE_DB_PASSWORD must be set.\n\n"
                "To get your database connection details:\n"
                "1. Go to your Supabase project dashboard\n"
                "2. Navigate to Settings > Database\n"
                "3. Find the 'Connection string' section\n"
                "4. Copy the 'URI' connection string and set it as DATABASE_URL,\n"
                "   OR copy the password and set it as SUPABASE_DB_PASSWORD\n\n"
                "Example:\n"
                "  DATABASE_URL=postgresql://postgres.[project-ref]:[password]@aws-0-us-east-1.pooler.supabase.com:6543/postgres\n"
                "  OR\n"
                "  SUPABASE_DB_PASSWORD=your-database-password"
            )
        
        # Construct connection string using pooler
        # Try different connection methods
        db_url = f"postgresql://postgres.{project_ref}:{db_password}@aws-0-us-east-1.pooler.supabase.com:6543/postgres"
        return db_url
    
    raise ValueError("Could not determine database connection string from SUPABASE_URL")


def read_sql_file(file_path: str) -> str:
    """Read SQL migration file."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Migration file not found: {file_path}")
    return path.read_text(encoding="utf-8")


def execute_migration():
    """Execute the database migration."""
    print("Starting database migration...")
    
    try:
        # Get connection string
        db_url = get_db_connection_string()
        print("✓ Database connection string obtained")
        
        # Read SQL file
        sql_file = Path(__file__).parent / "database_migrations.sql"
        sql_content = read_sql_file(str(sql_file))
        print(f"✓ Migration file loaded: {sql_file}")
        
        # Connect to database
        print("Connecting to database...")
        conn = psycopg2.connect(db_url)
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()
        print("✓ Connected to database")
        
        # Execute migration
        print("\nExecuting migration...")
        cursor.execute(sql_content)
        print("✓ Migration executed successfully")
        
        # Verify tables were created
        print("\nVerifying tables...")
        cursor.execute("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public' 
            AND table_name IN ('api_keys', 'invoices', 'users', 'audit_logs')
            ORDER BY table_name;
        """)
        tables = cursor.fetchall()
        table_names = [table[0] for table in tables]
        
        expected_tables = ['api_keys', 'audit_logs', 'invoices', 'users']
        missing_tables = set(expected_tables) - set(table_names)
        
        if missing_tables:
            print(f"⚠ Warning: Some tables are missing: {missing_tables}")
        else:
            print("✓ All expected tables exist:")
            for table in sorted(table_names):
                print(f"  - {table}")
        
        cursor.close()
        conn.close()
        print("\n✓ Migration completed successfully!")
        
    except Exception as e:
        print(f"\n✗ Migration failed: {str(e)}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    execute_migration()

