#!/usr/bin/env python3
"""
Script for analyzing EMCO Assessment Bot database.
Shows DB size, table statistics, and exports all data in human-readable format.
"""

import asyncio
import asyncpg
import json
import os
from datetime import datetime
from typing import Dict, Any, List, Optional
from pydantic_settings import BaseSettings
from pydantic import Field
from dotenv import load_dotenv

# Load environment variables
load_dotenv()


class Settings(BaseSettings):
    DATABASE_URL: str = Field(..., description="postgresql+asyncpg://...")
    
    model_config = {
        'env_file': '.env',
        'case_sensitive': False,
        'extra': 'ignore'  # Ignore extra fields from .env
    }


def normalize_db_url(database_url: str) -> str:
    """Normalize URL for asyncpg."""
    if database_url.startswith("postgresql+asyncpg://"):
        return database_url.replace("postgresql+asyncpg://", "postgresql://")
    return database_url


def format_bytes(size_bytes: int) -> str:
    """Formats size in bytes to human-readable format."""
    if size_bytes == 0:
        return "0 B"
    
    size_names = ["B", "KB", "MB", "GB", "TB"]
    i = 0
    while size_bytes >= 1024 and i < len(size_names) - 1:
        size_bytes /= 1024.0
        i += 1
    
    return f"{size_bytes:.2f} {size_names[i]}"


def format_datetime(dt) -> str:
    """Formats datetime to readable format."""
    if dt is None:
        return "N/A"
    if hasattr(dt, 'strftime'):
        return dt.strftime("%Y-%m-%d %H:%M:%S UTC")
    return str(dt)


class DatabaseAnalyzer:
    def __init__(self):
        self.settings = Settings()
        self.conn: Optional[asyncpg.Connection] = None
    
    async def connect(self):
        """Connect to database."""
        url = normalize_db_url(self.settings.DATABASE_URL)
        print(f"🔗 Connecting to database...")
        self.conn = await asyncpg.connect(url, timeout=30)
        print("✅ Connection established")
    
    async def disconnect(self):
        """Disconnect from database."""
        if self.conn:
            await self.conn.close()
            print("🔌 Connection closed")
    
    async def get_database_size(self) -> Dict[str, Any]:
        """Gets database size information."""
        print("\n📊 Analyzing database size...")
        
        # Total size of current DB
        db_size_query = """
        SELECT pg_size_pretty(pg_database_size(current_database())) as size,
               pg_database_size(current_database()) as size_bytes
        """
        
        db_size = await self.conn.fetchrow(db_size_query)
        
        # Table sizes
        tables_size_query = """
        SELECT 
            schemaname,
            tablename,
            pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) as size,
            pg_total_relation_size(schemaname||'.'||tablename) as size_bytes,
            pg_size_pretty(pg_relation_size(schemaname||'.'||tablename)) as table_size,
            pg_relation_size(schemaname||'.'||tablename) as table_size_bytes,
            pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename) - pg_relation_size(schemaname||'.'||tablename)) as indexes_size
        FROM pg_tables 
        WHERE schemaname = 'public'
        ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC
        """
        
        tables_info = await self.conn.fetch(tables_size_query)
        
        return {
            'database_size': db_size['size'],
            'database_size_bytes': db_size['size_bytes'],
            'tables': [dict(row) for row in tables_info]
        }
    
    async def get_table_statistics(self) -> Dict[str, Any]:
        """Gets statistics by table."""
        print("📈 Collecting table statistics...")
        
        stats = {}
        
        # List of our main tables
        tables = ['authorized_users', 'bot_ratings', 'case_stats', 'rating_invites']
        
        for table in tables:
            # Check table existence
            exists_query = """
            SELECT EXISTS (
                SELECT FROM information_schema.tables 
                WHERE table_schema = 'public' 
                AND table_name = $1
            )
            """
            
            exists = await self.conn.fetchval(exists_query, table)
            
            if not exists:
                stats[table] = {'exists': False}
                continue
            
            # Count records
            count_query = f"SELECT COUNT(*) FROM {table}"
            count = await self.conn.fetchval(count_query)
            
            # Column info
            columns_query = """
            SELECT column_name, data_type, is_nullable, column_default
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = $1
            ORDER BY ordinal_position
            """
            
            columns = await self.conn.fetch(columns_query, table)
            
            stats[table] = {
                'exists': True,
                'row_count': count,
                'columns': [dict(col) for col in columns]
            }
        
        return stats
    
    async def export_all_data(self) -> Dict[str, Any]:
        """Exports all data from database."""
        print("📤 Exporting all data...")
        
        data = {}
        
        # authorized_users
        try:
            users_query = """
            SELECT user_id, role, created_at
            FROM authorized_users
            ORDER BY created_at DESC
            """
            users = await self.conn.fetch(users_query)
            data['authorized_users'] = [
                {
                    'user_id': row['user_id'],
                    'role': row['role'],
                    'created_at': format_datetime(row['created_at'])
                }
                for row in users
            ]
        except Exception as e:
            data['authorized_users'] = {'error': str(e)}
        
        # bot_ratings
        try:
            ratings_query = """
            SELECT user_id, question, rating, updated_at
            FROM bot_ratings
            ORDER BY updated_at DESC
            """
            ratings = await self.conn.fetch(ratings_query)
            data['bot_ratings'] = [
                {
                    'user_id': row['user_id'],
                    'question': row['question'],
                    'rating': row['rating'],
                    'updated_at': format_datetime(row['updated_at'])
                }
                for row in ratings
            ]
        except Exception as e:
            data['bot_ratings'] = {'error': str(e)}
        
        # case_stats
        try:
            stats_query = """
            SELECT user_id, case_id, stat, cnt, updated_at
            FROM case_stats
            ORDER BY updated_at DESC
            """
            stats = await self.conn.fetch(stats_query)
            data['case_stats'] = [
                {
                    'user_id': row['user_id'],
                    'case_id': row['case_id'],
                    'stat': row['stat'],
                    'count': row['cnt'],
                    'updated_at': format_datetime(row['updated_at'])
                }
                for row in stats
            ]
        except Exception as e:
            data['case_stats'] = {'error': str(e)}
        
        # rating_invites
        try:
            invites_query = """
            SELECT user_id, sent_at
            FROM rating_invites
            ORDER BY sent_at DESC
            """
            invites = await self.conn.fetch(invites_query)
            data['rating_invites'] = [
                {
                    'user_id': row['user_id'],
                    'sent_at': format_datetime(row['sent_at'])
                }
                for row in invites
            ]
        except Exception as e:
            data['rating_invites'] = {'error': str(e)}
        
        return data
    
    async def get_aggregated_statistics(self) -> Dict[str, Any]:
        """Gets aggregated statistics."""
        print("🔢 Calculating aggregated statistics...")
        
        stats = {}
        
        try:
            # Users by role stats
            users_by_role_query = """
            SELECT role, COUNT(*) as count
            FROM authorized_users
            GROUP BY role
            ORDER BY count DESC
            """
            users_by_role = await self.conn.fetch(users_by_role_query)
            stats['users_by_role'] = {row['role']: row['count'] for row in users_by_role}
            
            # Ratings stats
            ratings_stats_query = """
            SELECT 
                question,
                COUNT(*) as total_responses,
                AVG(rating::float) as avg_rating,
                MIN(rating) as min_rating,
                MAX(rating) as max_rating
            FROM bot_ratings
            GROUP BY question
            ORDER BY question
            """
            ratings_stats = await self.conn.fetch(ratings_stats_query)
            stats['ratings_by_question'] = [
                {
                    'question': row['question'],
                    'total_responses': row['total_responses'],
                    'average_rating': round(float(row['avg_rating']), 2) if row['avg_rating'] else 0,
                    'min_rating': row['min_rating'],
                    'max_rating': row['max_rating']
                }
                for row in ratings_stats
            ]
            
            # Case stats
            case_stats_query = """
            SELECT 
                case_id,
                stat,
                COUNT(*) as user_count,
                SUM(cnt) as total_count
            FROM case_stats
            GROUP BY case_id, stat
            ORDER BY case_id, stat
            """
            case_stats = await self.conn.fetch(case_stats_query)
            stats['case_statistics'] = [
                {
                    'case_id': row['case_id'],
                    'stat_type': row['stat'],
                    'unique_users': row['user_count'],
                    'total_occurrences': row['total_count']
                }
                for row in case_stats
            ]
            
            # User activity
            user_activity_query = """
            SELECT 
                COUNT(DISTINCT user_id) as total_active_users,
                COUNT(DISTINCT CASE WHEN rating IS NOT NULL THEN user_id END) as users_with_ratings,
                COUNT(DISTINCT CASE WHEN cnt > 0 THEN user_id END) as users_with_case_activity
            FROM authorized_users au
            LEFT JOIN bot_ratings br ON au.user_id = br.user_id
            LEFT JOIN case_stats cs ON au.user_id = cs.user_id
            """
            activity = await self.conn.fetchrow(user_activity_query)
            stats['user_activity'] = dict(activity) if activity else {}
            
        except Exception as e:
            stats['error'] = str(e)
        
        return stats
    
    def print_size_report(self, size_info: Dict[str, Any]):
        """Prints DB size report."""
        print("\n" + "="*60)
        print("📊 DATABASE SIZE REPORT")
        print("="*60)
        
        print(f"\n🗄️  Total DB size: {size_info['database_size']}")
        print(f"    ({format_bytes(size_info['database_size_bytes'])})")
        
        print(f"\n📋 Table sizes:")
        for table in size_info['tables']:
            print(f"  • {table['tablename']}: {table['size']}")
            print(f"    - Data: {table['table_size']}")
            print(f"    - Indexes: {table['indexes_size']}")
    
    def print_statistics_report(self, stats: Dict[str, Any]):
        """Prints statistical report."""
        print("\n" + "="*60)
        print("📈 TABLE STATISTICS")
        print("="*60)
        
        for table_name, table_stats in stats.items():
            print(f"\n📊 Table: {table_name}")
            
            if not table_stats.get('exists', True):
                print("  ❌ Table does not exist")
                continue
            
            print(f"  📝 Record count: {table_stats['row_count']:,}")
            print(f"  🏗️  Structure:")
            
            for col in table_stats['columns']:
                nullable = "NULL" if col['is_nullable'] == 'YES' else "NOT NULL"
                default = f" DEFAULT {col['column_default']}" if col['column_default'] else ""
                print(f"    - {col['column_name']}: {col['data_type']} {nullable}{default}")
    
    def print_aggregated_report(self, agg_stats: Dict[str, Any]):
        """Prints aggregated report."""
        print("\n" + "="*60)
        print("🔢 AGGREGATED STATISTICS")
        print("="*60)
        
        if 'users_by_role' in agg_stats:
            print(f"\n👥 Users by role:")
            for role, count in agg_stats['users_by_role'].items():
                print(f"  • {role}: {count:,} users")
        
        if 'ratings_by_question' in agg_stats:
            print(f"\n⭐ Ratings statistics:")
            for rating in agg_stats['ratings_by_question']:
                print(f"  • {rating['question']}:")
                print(f"    - Responses: {rating['total_responses']:,}")
                print(f"    - Avg rating: {rating['average_rating']}/10")
                print(f"    - Range: {rating['min_rating']}-{rating['max_rating']}")
        
        if 'case_statistics' in agg_stats:
            print(f"\n📊 Case statistics:")
            current_case = None
            for case_stat in agg_stats['case_statistics']:
                if case_stat['case_id'] != current_case:
                    current_case = case_stat['case_id']
                    print(f"  • Case: {current_case}")
                
                print(f"    - {case_stat['stat_type']}: {case_stat['unique_users']} users, {case_stat['total_occurrences']} times")
        
        if 'user_activity' in agg_stats:
            activity = agg_stats['user_activity']
            print(f"\n🎯 User activity:")
            print(f"  • Total active users: {activity.get('total_active_users', 0):,}")
            print(f"  • Users with ratings: {activity.get('users_with_ratings', 0):,}")
            print(f"  • Users with case activity: {activity.get('users_with_case_activity', 0):,}")
    
    def save_data_to_files(self, data: Dict[str, Any], size_info: Dict[str, Any], 
                          stats: Dict[str, Any], agg_stats: Dict[str, Any]):
        """Saves all data to files."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Full data dump to JSON
        full_data = {
            'export_timestamp': datetime.now().isoformat(),
            'database_size': size_info,
            'table_statistics': stats,
            'aggregated_statistics': agg_stats,
            'raw_data': data
        }
        
        json_filename = f"db_export_{timestamp}.json"
        with open(json_filename, 'w', encoding='utf-8') as f:
            json.dump(full_data, f, ensure_ascii=False, indent=2, default=str)
        
        # Human-readable report
        report_filename = f"db_report_{timestamp}.txt"
        with open(report_filename, 'w', encoding='utf-8') as f:
            f.write("EMCO Assessment Bot - Database Analysis\n")
            f.write(f"Created: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("="*60 + "\n\n")
            
            # DB Size
            f.write(f"DATABASE SIZE\n")
            f.write(f"Total size: {size_info['database_size']}\n\n")
            
            f.write("Table sizes:\n")
            for table in size_info['tables']:
                f.write(f"  {table['tablename']}: {table['size']}\n")
            f.write("\n")
            
            # Statistics
            f.write("TABLE STATISTICS\n")
            for table_name, table_stats in stats.items():
                if table_stats.get('exists', True):
                    f.write(f"{table_name}: {table_stats['row_count']:,} records\n")
            f.write("\n")
            
            # Data
            f.write("TABLE CONTENTS\n")
            f.write("-" * 40 + "\n\n")
            
            for table_name, table_data in data.items():
                f.write(f"{table_name.upper()}:\n")
                if isinstance(table_data, list):
                    for i, record in enumerate(table_data, 1):
                        f.write(f"  Record {i}:\n")
                        for key, value in record.items():
                            f.write(f"    {key}: {value}\n")
                        f.write("\n")
                else:
                    f.write(f"  Error: {table_data}\n")
                f.write("-" * 40 + "\n")
        
        print(f"\n💾 Data saved:")
        print(f"  📄 JSON dump: {json_filename}")
        print(f"  📄 Text report: {report_filename}")
    
    async def run_full_analysis(self):
        """Runs full database analysis."""
        try:
            await self.connect()
            
            # Get all info
            size_info = await self.get_database_size()
            stats = await self.get_table_statistics()
            agg_stats = await self.get_aggregated_statistics()
            data = await self.export_all_data()
            
            # Print reports
            self.print_size_report(size_info)
            self.print_statistics_report(stats)
            self.print_aggregated_report(agg_stats)
            
            # Save to files
            self.save_data_to_files(data, size_info, stats, agg_stats)
            
            print(f"\n✅ Analysis completed successfully!")
            
        except Exception as e:
            print(f"\n❌ Analysis error: {e}")
            raise
        finally:
            await self.disconnect()


async def main():
    """Main function."""
    print("🚀 EMCO Assessment Bot - Database Analyzer")
    print("="*60)
    
    # Check env vars
    if not os.getenv('DATABASE_URL'):
        print("❌ Error: DATABASE_URL environment variable not found")
        print("Ensure .env file exists and contains DATABASE_URL")
        return
    
    analyzer = DatabaseAnalyzer()
    await analyzer.run_full_analysis()


if __name__ == "__main__":
    asyncio.run(main())
