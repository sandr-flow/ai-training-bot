#!/usr/bin/env python3
"""
Utility script to reset user statistics.
Allows testing survey logic for "new" users.

Usage:
    python reset_user_stats.py <user_id>
    python reset_user_stats.py --all  # Reset for all users (CAUTION!)

Examples:
    python reset_user_stats.py 123456789
    python reset_user_stats.py --all
"""

import asyncio
import sys
from pathlib import Path
from typing import Optional

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import asyncpg
from app.config.settings import Settings
from app.services.auth import normalize_db_url


async def reset_user_stats(user_id: Optional[int] = None, reset_all: bool = False) -> None:
    """Reset statistics for a user or all users."""
    settings = Settings()
    
    if not settings.DATABASE_URL:
        print("❌ DATABASE_URL not set in .env file")
        return
    
    url = normalize_db_url(settings.DATABASE_URL)
    
    try:
        conn = await asyncpg.connect(url, timeout=10)
    except Exception as e:
        print(f"❌ DB connection error: {e}")
        return
    
    try:
        if reset_all:
            print("🔄 Resetting statistics for ALL users...")
            
            # Reset case counters
            result1 = await conn.execute("DELETE FROM case_stats")
            print(f"   Deleted case_stats records: {result1.split()[-1]}")
            
            # Reset rating invites
            result2 = await conn.execute("DELETE FROM rating_invites") 
            print(f"   Deleted rating_invites records: {result2.split()[-1]}")
            
            # Reset ratings (optional - uncomment if needed)
            # result3 = await conn.execute("DELETE FROM bot_ratings")
            # print(f"   Deleted bot_ratings records: {result3.split()[-1]}")
            
            print("✅ Statistics for all users reset!")
            
        elif user_id:
            print(f"🔄 Resetting statistics for user {user_id}...")
            
            # Check if user data exists
            stats_count = await conn.fetchval(
                "SELECT COUNT(*) FROM case_stats WHERE user_id = $1", user_id
            )
            invite_exists = await conn.fetchval(
                "SELECT COUNT(*) FROM rating_invites WHERE user_id = $1", user_id
            )
            ratings_count = await conn.fetchval(
                "SELECT COUNT(*) FROM bot_ratings WHERE user_id = $1", user_id
            )
            
            print(f"   Found case_stats records: {stats_count}")
            print(f"   Found rating_invites records: {invite_exists}")
            print(f"   Found bot_ratings records: {ratings_count}")
            
            if stats_count == 0 and invite_exists == 0 and ratings_count == 0:
                print("   User already looks like new (no data)")
                return
            
            # Reset case counters
            result1 = await conn.execute(
                "DELETE FROM case_stats WHERE user_id = $1", user_id
            )
            print(f"   Deleted case_stats records: {result1.split()[-1]}")
            
            # Reset rating invites
            result2 = await conn.execute(
                "DELETE FROM rating_invites WHERE user_id = $1", user_id
            )
            print(f"   Deleted rating_invites records: {result2.split()[-1]}")
            
            # Reset ratings (optional - uncomment if needed)
            # result3 = await conn.execute(
            #     "DELETE FROM bot_ratings WHERE user_id = $1", user_id
            # )
            # print(f"   Deleted bot_ratings records: {result3.split()[-1]}")
            
            print(f"✅ Statistics for user {user_id} reset!")
            print("   This user will now receive a survey invite after the first completed case")
        
        else:
            print("❌ user_id or --all flag not specified")
            
    except Exception as e:
        print(f"❌ Error executing queries: {e}")
        
    finally:
        await conn.close()


async def show_user_stats(user_id: int) -> None:
    """Show current statistics for a user."""
    settings = Settings()
    
    if not settings.DATABASE_URL:
        print("❌ DATABASE_URL not set in .env file")
        return
    
    url = normalize_db_url(settings.DATABASE_URL)
    
    try:
        conn = await asyncpg.connect(url, timeout=10)
    except Exception as e:
        print(f"❌ DB connection error: {e}")
        return
    
    try:
        print(f"📊 Statistics for user {user_id}:")
        
        # Case statistics
        case_stats = await conn.fetch(
            """
            SELECT case_id, stat, cnt, updated_at 
            FROM case_stats 
            WHERE user_id = $1 
            ORDER BY case_id, stat
            """, 
            user_id
        )
        
        if case_stats:
            print("\n   Case statistics:")
            for row in case_stats:
                print(f"     {row['case_id']}.{row['stat']}: {row['cnt']} (updated: {row['updated_at']})")
        else:
            print("   Case statistics: none")
        
        # Survey invites
        invite = await conn.fetchrow(
            "SELECT sent_at FROM rating_invites WHERE user_id = $1", user_id
        )
        
        if invite:
            print(f"   Survey invite: sent {invite['sent_at']}")
        else:
            print("   Survey invite: not sent")
        
        # Ratings
        ratings = await conn.fetch(
            "SELECT question, rating, updated_at FROM bot_ratings WHERE user_id = $1", user_id
        )
        
        if ratings:
            print("\n   Bot ratings:")
            for row in ratings:
                print(f"     {row['question']}: {row['rating']}/10 (updated: {row['updated_at']})")
        else:
            print("   Bot ratings: none")
            
    except Exception as e:
        print(f"❌ Error executing queries: {e}")
        
    finally:
        await conn.close()


def print_usage():
    """Show usage help."""
    print("""
Utility script to reset user statistics

Usage:
    python reset_user_stats.py <user_id>           # Reset for specific user
    python reset_user_stats.py --all               # Reset for ALL users (CAUTION!)
    python reset_user_stats.py --show <user_id>    # Show user statistics
    python reset_user_stats.py --help              # Show this help

Examples:
    python reset_user_stats.py 123456789
    python reset_user_stats.py --show 123456789
    python reset_user_stats.py --all

What gets reset:
    - Case counters (started, completed, out_of_moves, auto_finished)
    - Survey invites (sent flag)
    - Bot ratings (commented out by default)

After reset, the user will receive a survey invite after the first completed case.
""")


async def main():
    if len(sys.argv) < 2:
        print_usage()
        return
    
    arg = sys.argv[1]
    
    if arg in ("--help", "-h"):
        print_usage()
        return
    
    if arg == "--all":
        response = input("⚠️  WARNING! This will reset statistics for ALL users. Continue? (yes/no): ")
        if response.lower() == "yes":
            await reset_user_stats(reset_all=True)
        else:
            print("Operation cancelled")
        return
    
    if arg == "--show":
        if len(sys.argv) < 3:
            print("❌ user_id not specified for showing statistics")
            print("Usage: python reset_user_stats.py --show <user_id>")
            return
        
        try:
            user_id = int(sys.argv[2])
            await show_user_stats(user_id)
        except ValueError:
            print("❌ user_id must be a number")
        return
    
    # Normal reset for specific user
    try:
        user_id = int(arg)
        await reset_user_stats(user_id=user_id)
    except ValueError:
        print("❌ user_id must be a number")
        print_usage()


if __name__ == "__main__":
    asyncio.run(main())
