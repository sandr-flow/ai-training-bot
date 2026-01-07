#!/usr/bin/env python3
"""
Database health check after migrations.
Checks:
1. Database connection
2. Presence of all required tables
3. Alembic migration version
4. Table structure correctness
5. Basic operations functionality

Usage:
    python standalone/check_db_health.py
"""

import asyncio
import sys
import os
from pathlib import Path
from typing import Dict, List, Any

# Add project root to PYTHONPATH
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import asyncpg
from dotenv import load_dotenv
from app.services.auth import normalize_db_url

load_dotenv()


class DatabaseHealthChecker:
    """Database health checker."""
    
    # Required tables for bot operation
    REQUIRED_TABLES = [
        'authorized_users',
        'bot_ratings',
        'case_stats',
        'rating_invites',
        'conversations',
        'fsm_storage',
        'alembic_version',
        'rating_comments',
    ]
    
    # Expected structure of key tables
    EXPECTED_COLUMNS = {
        'authorized_users': ['user_id', 'role', 'created_at'],
        'bot_ratings': ['user_id', 'question', 'rating', 'updated_at'],
        'case_stats': ['user_id', 'case_id', 'stat', 'cnt', 'updated_at'],
        'conversations': ['id', 'user_id', 'provider_type', 'role', 'content', 'created_at'],
        'fsm_storage': ['storage_key', 'user_id', 'chat_id', 'state', 'data', 'updated_at'],
        'alembic_version': ['version_num'],
    }
    
    def __init__(self):
        self.conn = None
        self.errors = []
        self.warnings = []
        self.success = []
    
    async def connect(self) -> bool:
        """Connect to database."""
        database_url = os.getenv("DATABASE_URL")
        if not database_url:
            self.errors.append("❌ DATABASE_URL not set in .env")
            return False
        
        try:
            url = normalize_db_url(database_url)
            print(f"🔗 Connecting to DB...")
            self.conn = await asyncpg.connect(url, timeout=10)
            self.success.append("✅ DB connection established")
            return True
        except asyncpg.PostgresConnectionError as e:
            self.errors.append(f"❌ Failed to connect to DB: {e}")
            return False
        except Exception as e:
            self.errors.append(f"❌ Connection error: {e}")
            return False
    
    async def check_tables_exist(self) -> bool:
        """Check presence of all required tables."""
        print(f"\n📋 Checking tables presence...")
        
        query = """
        SELECT tablename 
        FROM pg_tables 
        WHERE schemaname = 'public'
        ORDER BY tablename
        """
        
        try:
            rows = await self.conn.fetch(query)
            existing_tables = [row['tablename'] for row in rows]
            
            missing_tables = []
            for table in self.REQUIRED_TABLES:
                if table in existing_tables:
                    self.success.append(f"  ✅ Table '{table}' exists")
                else:
                    missing_tables.append(table)
                    self.errors.append(f"  ❌ Table '{table}' NOT FOUND")
            
            if missing_tables:
                self.errors.append(f"❌ Missing tables: {', '.join(missing_tables)}")
                return False
            
            self.success.append(f"✅ All {len(self.REQUIRED_TABLES)} required tables found")
            return True
            
        except Exception as e:
            self.errors.append(f"❌ Error checking tables: {e}")
            return False
    
    async def check_alembic_version(self) -> bool:
        """Check Alembic migration version."""
        print(f"\n🔍 Checking migration version...")
        
        try:
            query = "SELECT version_num FROM alembic_version"
            rows = await self.conn.fetch(query)
            
            if not rows:
                self.errors.append("❌ Table alembic_version is empty - migrations not applied!")
                return False
            
            version = rows[0]['version_num']
            self.success.append(f"✅ Migration version: {version}")
            
            # Check strictly that this is not the very first migration (should be current)
            if len(version) < 12:
                self.warnings.append(f"⚠️  Suspicious migration version: {version}")
            
            return True
            
        except Exception as e:
            self.errors.append(f"❌ Error checking version: {e}")
            return False
    
    async def check_table_structure(self) -> bool:
        """Check structure of key tables."""
        print(f"\n🏗️  Checking table structure...")
        
        all_ok = True
        
        for table_name, expected_columns in self.EXPECTED_COLUMNS.items():
            try:
                query = """
                SELECT column_name 
                FROM information_schema.columns 
                WHERE table_schema = 'public' AND table_name = $1
                ORDER BY ordinal_position
                """
                
                rows = await self.conn.fetch(query, table_name)
                existing_columns = [row['column_name'] for row in rows]
                
                missing_columns = [col for col in expected_columns if col not in existing_columns]
                
                if missing_columns:
                    self.errors.append(f"  ❌ Table '{table_name}': missing columns {missing_columns}")
                    all_ok = False
                else:
                    self.success.append(f"  ✅ Table '{table_name}': structure correct")
                    
            except Exception as e:
                self.errors.append(f"  ❌ Error checking '{table_name}': {e}")
                all_ok = False
        
        if all_ok:
            self.success.append("✅ Structure of all tables is correct")
        
        return all_ok
    
    async def check_basic_operations(self) -> bool:
        """Check basic DB operations."""
        print(f"\n⚙️  Checking basic operations...")
        
        try:
            # Check read
            count = await self.conn.fetchval("SELECT COUNT(*) FROM authorized_users")
            self.success.append(f"  ✅ Read: found {count} users")
            
            # Check write (transaction with rollback)
            async with self.conn.transaction():
                test_user_id = 999999999
                # Use valid role 'user' (CHECK constraint on role exists)
                await self.conn.execute(
                    "INSERT INTO authorized_users (user_id, role) VALUES ($1, $2) ON CONFLICT DO NOTHING",
                    test_user_id, 'user'
                )
                # Verify record exists
                exists = await self.conn.fetchval(
                    "SELECT EXISTS(SELECT 1 FROM authorized_users WHERE user_id = $1)",
                    test_user_id
                )
                if exists:
                    self.success.append("  ✅ Write: test insert successful")
                else:
                    self.warnings.append("  ⚠️  Write: test insert not performed (might already exist)")
                
                # Rollback transaction (do not save test data)
                raise Exception("Test rollback")
                
        except Exception as e:
            if "Test rollback" in str(e):
                self.success.append("  ✅ Transactions: rollback works correctly")
            else:
                self.errors.append(f"  ❌ Error checking operations: {e}")
                return False
        
        self.success.append("✅ Basic operations work correctly")
        return True
    
    async def check_indexes(self) -> bool:
        """Check presence of indexes."""
        print(f"\n📇 Checking indexes...")
        
        try:
            query = """
            SELECT 
                schemaname,
                tablename,
                indexname,
                indexdef
            FROM pg_indexes
            WHERE schemaname = 'public'
            ORDER BY tablename, indexname
            """
            
            rows = await self.conn.fetch(query)
            
            if not rows:
                self.warnings.append("⚠️  No indexes found (might be normal for new DB)")
                return True
            
            index_count = len(rows)
            self.success.append(f"✅ Indexes found: {index_count}")
            
            # Group by tables
            tables_with_indexes = {}
            for row in rows:
                table = row['tablename']
                if table not in tables_with_indexes:
                    tables_with_indexes[table] = []
                tables_with_indexes[table].append(row['indexname'])
            
            for table, indexes in tables_with_indexes.items():
                self.success.append(f"  ✅ {table}: {len(indexes)} indexes")
            
            return True
            
        except Exception as e:
            self.warnings.append(f"⚠️  Failed to check indexes: {e}")
            return True  # Not critical
    
    async def disconnect(self):
        """Close connection."""
        if self.conn:
            await self.conn.close()
            print(f"\n🔌 Connection closed")
    
    def print_report(self):
        """Print final report."""
        print("\n" + "="*70)
        print("📊 FINAL DB HEALTH REPORT")
        print("="*70)
        
        if self.success:
            print(f"\n✅ SUCCESS ({len(self.success)}):")
            for msg in self.success:
                print(f"   {msg}")
        
        if self.warnings:
            print(f"\n⚠️  WARNINGS ({len(self.warnings)}):")
            for msg in self.warnings:
                print(f"   {msg}")
        
        if self.errors:
            print(f"\n❌ ERRORS ({len(self.errors)}):")
            for msg in self.errors:
                print(f"   {msg}")
        
        print("\n" + "="*70)
        
        if self.errors:
            print("🔴 STATUS: DB NOT READY FOR OPERATION")
            print("   Fix errors above")
            return False
        elif self.warnings:
            print("🟡 STATUS: DB OPERATIONAL WITH WARNINGS")
            print("   Recommended to check warnings")
            return True
        else:
            print("🟢 STATUS: DB FULLY HEALTHY")
            print("   All checks passed successfully!")
            return True
    
    async def run_all_checks(self) -> bool:
        """Run all checks."""
        try:
            if not await self.connect():
                return False
            
            checks = [
                self.check_tables_exist(),
                self.check_alembic_version(),
                self.check_table_structure(),
                self.check_basic_operations(),
                self.check_indexes(),
            ]
            
            # Execute all checks
            for check in checks:
                await check
            
            return True
            
        except Exception as e:
            self.errors.append(f"❌ Critical error: {e}")
            return False
        finally:
            await self.disconnect()


async def main():
    """Main function."""
    print("🚀 DB HEALTH CHECK - EMCO Assessment Bot")
    print("="*70)
    
    checker = DatabaseHealthChecker()
    await checker.run_all_checks()
    is_healthy = checker.print_report()
    
    # Return exit code
    sys.exit(0 if is_healthy else 1)


if __name__ == "__main__":
    asyncio.run(main())
