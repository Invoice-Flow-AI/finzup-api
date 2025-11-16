"""
Database initialization and migration module.
Automatically validates database schema on startup and runs migrations if needed.
"""

import os
from pathlib import Path
from typing import List, Set, Optional, Tuple
import logging

logger = logging.getLogger(__name__)

try:
    import psycopg2
    from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
    PSYCOPG2_AVAILABLE = True
except ImportError:
    PSYCOPG2_AVAILABLE = False
    logger.warning("psycopg2 not available. Automatic migrations will be disabled.")


# Required tables - only check if tables exist, not indexes (indexes are non-critical)
REQUIRED_TABLES = ["api_keys", "invoices", "users", "audit_logs"]

# Critical columns per table - only check these to ensure schema is correct
# If a table exists but is missing critical columns, we'll run migration
CRITICAL_COLUMNS = {
    "api_keys": ["id", "name", "key_hash"],
    "invoices": ["id", "invoice_number", "total_amount"],
    "users": ["id", "email", "hashed_password"],
    "audit_logs": ["id", "file_name", "status"]
}


def get_db_connection_string() -> Optional[str]:
    """Get database connection string from environment."""
    # Load .env if available
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    
    # Try to get direct database connection string from environment
    db_url = os.getenv("DATABASE_URL")
    if db_url:
        # Remove query parameters (like ?pgbouncer=true) as psycopg2 doesn't support them
        if '?' in db_url:
            db_url = db_url.split('?')[0]
        return db_url
    
    return None


def check_table_exists(cursor, table_name: str) -> bool:
    """Check if a table exists in the database."""
    cursor.execute("""
        SELECT EXISTS (
            SELECT FROM information_schema.tables 
            WHERE table_schema = 'public' 
            AND table_name = %s
        );
    """, (table_name,))
    return cursor.fetchone()[0]


def check_column_exists(cursor, table_name: str, column_name: str) -> bool:
    """Check if a column exists in a table."""
    cursor.execute("""
        SELECT EXISTS (
            SELECT FROM information_schema.columns 
            WHERE table_schema = 'public' 
            AND table_name = %s 
            AND column_name = %s
        );
    """, (table_name, column_name))
    return cursor.fetchone()[0]


def check_index_exists(cursor, index_name: str) -> bool:
    """Check if an index exists."""
    cursor.execute("""
        SELECT EXISTS (
            SELECT FROM pg_indexes 
            WHERE schemaname = 'public' 
            AND indexname = %s
        );
    """, (index_name,))
    return cursor.fetchone()[0]


def validate_table_exists_and_has_schema(cursor, table_name: str) -> Tuple[bool, List[str]]:
    """
    Validate that a table exists and has critical columns.
    Returns (is_valid, missing_items) where missing_items is a list of missing items.
    Only returns False if table is missing or critical columns are missing.
    """
    missing_items = []
    
    # Check if table exists - this is the most important check
    if not check_table_exists(cursor, table_name):
        missing_items.append(f"table '{table_name}'")
        return False, missing_items
    
    # Only check critical columns - if table exists but missing critical columns, schema might be outdated
    critical_cols = CRITICAL_COLUMNS.get(table_name, [])
    for column in critical_cols:
        if not check_column_exists(cursor, table_name, column):
            missing_items.append(f"column '{table_name}.{column}'")
    
    return len(missing_items) == 0, missing_items


def validate_database_schema() -> Tuple[bool, List[str], bool]:
    """
    Validate that all required tables exist and have critical columns.
    Returns (is_valid, missing_items, connection_ok).
    - is_valid: True if all tables exist with critical columns
    - missing_items: List of missing tables/columns
    - connection_ok: True if database connection was successful
    """
    if not PSYCOPG2_AVAILABLE:
        logger.warning("Cannot validate schema: psycopg2 not available")
        return False, ["psycopg2 not installed"], False
    
    db_url = get_db_connection_string()
    if not db_url:
        logger.warning("Cannot validate schema: DATABASE_URL not set")
        return False, ["DATABASE_URL not set"], False
    
    try:
        conn = psycopg2.connect(db_url)
        cursor = conn.cursor()
        
        all_missing = []
        all_valid = True
        
        # Check each required table
        for table_name in REQUIRED_TABLES:
            is_valid, missing = validate_table_exists_and_has_schema(cursor, table_name)
            
            if not is_valid:
                all_valid = False
                all_missing.extend(missing)
        
        cursor.close()
        conn.close()
        
        return all_valid, all_missing, True
        
    except psycopg2.OperationalError as e:
        logger.error(f"Database connection error: {e}")
        return False, [f"Database connection failed: {str(e)}"], False
    except Exception as e:
        logger.error(f"Error validating database schema: {e}")
        return False, [f"Validation error: {str(e)}"], False


def run_migration() -> bool:
    """Run the database migration script."""
    if not PSYCOPG2_AVAILABLE:
        logger.error("Cannot run migration: psycopg2 not available")
        return False
    
    db_url = get_db_connection_string()
    if not db_url:
        logger.error("Cannot run migration: DATABASE_URL not set")
        return False
    
    try:
        # Read SQL file
        migration_file = Path(__file__).parent.parent / "database_migrations.sql"
        if not migration_file.exists():
            logger.error(f"Migration file not found: {migration_file}")
            return False
        
        sql_content = migration_file.read_text(encoding="utf-8")
        
        # Connect and execute
        logger.info("Connecting to database to run migration...")
        conn = psycopg2.connect(db_url)
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()
        
        logger.info("Executing migration...")
        cursor.execute(sql_content)
        
        cursor.close()
        conn.close()
        
        logger.info("Migration completed successfully")
        return True
        
    except Exception as e:
        logger.error(f"Migration failed: {e}")
        return False


def initialize_database() -> bool:
    """
    Initialize the database by validating schema and running migrations if needed.
    Only runs migration if tables are actually missing or critical columns are missing.
    Returns True if database is ready, False otherwise.
    
    Note: This function requires DATABASE_URL to be set. If not set, it will log a warning
    but return True to allow the app to continue (in case it uses Supabase REST API only).
    """
    db_url = get_db_connection_string()
    if not db_url:
        logger.warning("DATABASE_URL not set. Skipping automatic schema validation.")
        logger.warning("The app will continue, but database migrations must be run manually.")
        logger.warning("To enable automatic migrations, set DATABASE_URL in your .env file.")
        return True  # Don't block app startup if DATABASE_URL is not set
    
    logger.info("Validating database schema...")
    
    is_valid, missing_items, connection_ok = validate_database_schema()
    
    if not connection_ok:
        logger.error("Cannot connect to database. Skipping automatic migration.")
        logger.error("Please check your DATABASE_URL and database connectivity.")
        return False
    
    if is_valid:
        logger.info("✓ Database schema is valid - all required tables exist")
        return True
    
    # Only run migration if we have missing tables or critical columns
    # Check if any missing items are actually tables (not just indexes or non-critical columns)
    missing_tables = [item for item in missing_items if item.startswith("table '")]
    missing_critical_columns = [item for item in missing_items if item.startswith("column '")]
    
    if not missing_tables and not missing_critical_columns:
        # Only missing non-critical items (like indexes), schema is fine
        logger.info("✓ Database schema is valid - all required tables exist")
        return True
    
    if missing_tables:
        logger.warning(f"Missing tables detected: {', '.join(missing_tables)}")
    if missing_critical_columns:
        logger.warning(f"Missing critical columns detected: {', '.join(missing_critical_columns)}")
    
    logger.info("Running migration to create missing tables/columns...")
    
    if run_migration():
        # Validate again after migration
        logger.info("Re-validating database schema after migration...")
        is_valid, missing_items, connection_ok = validate_database_schema()
        
        if is_valid:
            logger.info("✓ Database schema is now valid after migration")
            return True
        else:
            # Check again if we still have missing tables/columns
            still_missing_tables = [item for item in missing_items if item.startswith("table '")]
            still_missing_columns = [item for item in missing_items if item.startswith("column '")]
            
            if still_missing_tables or still_missing_columns:
                logger.error(f"Database schema still invalid after migration.")
                logger.error(f"Still missing: {', '.join(still_missing_tables + still_missing_columns)}")
                logger.error("Please check the migration script and database connection.")
                return False
            else:
                # Only non-critical items missing, that's fine
                logger.info("✓ Database schema is valid - all required tables exist")
                return True
    else:
        logger.error("Automatic migration failed. Please run migration manually:")
        logger.error("  python run_migration.py")
        return False

