#!/usr/bin/env python3
"""
Interactive helper for bot testing.
Allows easy user statistics management for testing.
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


class TestHelper:
    def __init__(self):
        self.settings = Settings()
        self.conn: Optional[asyncpg.Connection] = None
    
    async def connect(self) -> bool:
        """Connect to database."""
        if not self.settings.DATABASE_URL:
            print("❌ DATABASE_URL not set in .env file")
            return False
        
        url = normalize_db_url(self.settings.DATABASE_URL)
        
        try:
            self.conn = await asyncpg.connect(url, timeout=10)
            return True
        except Exception as e:
            print(f"❌ DB connection error: {e}")
            return False
    
    async def disconnect(self):
        """Disconnect from database."""
        if self.conn:
            await self.conn.close()
    
    async def find_users(self) -> list:
        """Find all users with any activity."""
        if not self.conn:
            return []
        
        users = await self.conn.fetch("""
            SELECT DISTINCT user_id, 
                   (SELECT role FROM authorized_users WHERE user_id = u.user_id) as role,
                   (SELECT COUNT(*) FROM case_stats WHERE user_id = u.user_id AND stat = 'completed') as completed_cases,
                   (SELECT sent_at FROM rating_invites WHERE user_id = u.user_id) as invite_sent,
                   (SELECT COUNT(*) FROM bot_ratings WHERE user_id = u.user_id) as ratings_given
            FROM (
                SELECT user_id FROM case_stats
                UNION 
                SELECT user_id FROM rating_invites
                UNION 
                SELECT user_id FROM bot_ratings
                UNION
                SELECT user_id FROM authorized_users
            ) u
            ORDER BY user_id
        """)
        
        return users
    
    async def show_user_details(self, user_id: int):
        """Show detailed user information."""
        if not self.conn:
            return
        
        print(f"\n📊 Detailed statistics for user {user_id}:")
        
        # User role
        role = await self.conn.fetchval(
            "SELECT role FROM authorized_users WHERE user_id = $1", user_id
        )
        print(f"   Role: {role or 'not authorized'}")
        
        # Case statistics
        case_stats = await self.conn.fetch("""
            SELECT case_id, stat, cnt, updated_at 
            FROM case_stats 
            WHERE user_id = $1 
            ORDER BY case_id, stat
        """, user_id)
        
        if case_stats:
            print("\n   📈 Case statistics:")
            current_case = None
            for row in case_stats:
                if current_case != row['case_id']:
                    current_case = row['case_id']
                    print(f"     🎯 {current_case}:")
                print(f"       {row['stat']}: {row['cnt']} (updated: {row['updated_at'].strftime('%Y-%m-%d %H:%M')})")
        else:
            print("   📈 Case statistics: none")
        
        # Survey invites
        invite = await self.conn.fetchrow(
            "SELECT sent_at FROM rating_invites WHERE user_id = $1", user_id
        )
        
        if invite:
            print(f"\n   📧 Survey invite: sent {invite['sent_at'].strftime('%Y-%m-%d %H:%M:%S')}")
        else:
            print("\n   📧 Survey invite: not sent")
        
        # Ratings
        ratings = await self.conn.fetch(
            "SELECT question, rating, updated_at FROM bot_ratings WHERE user_id = $1 ORDER BY updated_at", user_id
        )
        
        if ratings:
            print("\n   ⭐ Bot ratings:")
            for row in ratings:
                print(f"     {row['question']}: {row['rating']}/10 (date: {row['updated_at'].strftime('%Y-%m-%d %H:%M')})")
        else:
            print("\n   ⭐ Bot ratings: none")
    
    async def reset_user(self, user_id: int, include_ratings: bool = False):
        """Reset user statistics."""
        if not self.conn:
            return
        
        print(f"🔄 Resetting statistics for user {user_id}...")
        
        # Reset case counters
        result1 = await self.conn.execute(
            "DELETE FROM case_stats WHERE user_id = $1", user_id
        )
        deleted_stats = int(result1.split()[-1])
        
        # Reset rating invites
        result2 = await self.conn.execute(
            "DELETE FROM rating_invites WHERE user_id = $1", user_id
        )
        deleted_invites = int(result2.split()[-1])
        
        deleted_ratings = 0
        if include_ratings:
            # Reset ratings
            result3 = await self.conn.execute(
                "DELETE FROM bot_ratings WHERE user_id = $1", user_id
            )
            deleted_ratings = int(result3.split()[-1])
        
        print(f"   ✅ Deleted case_stats records: {deleted_stats}")
        print(f"   ✅ Deleted rating_invites records: {deleted_invites}")
        if include_ratings:
            print(f"   ✅ Deleted bot_ratings records: {deleted_ratings}")
        
        print(f"✅ User {user_id} now looks like new!")
    
    async def show_menu(self):
        """Show main menu."""
        while True:
            print("\n" + "="*50)
            print("🤖 EMCO BOT TEST HELPER")
            print("="*50)
            print("1. Show all users")
            print("2. Detailed user info")
            print("3. Reset user statistics")
            print("4. Reset user statistics (including ratings)")
            print("5. Find users ready for survey")
            print("0. Exit")
            print("="*50)
            
            choice = input("Select action (0-5): ").strip()
            
            if choice == "0":
                print("👋 Goodbye!")
                break
            elif choice == "1":
                await self.show_all_users()
            elif choice == "2":
                await self.show_user_info()
            elif choice == "3":
                await self.reset_user_stats(include_ratings=False)
            elif choice == "4":
                await self.reset_user_stats(include_ratings=True)
            elif choice == "5":
                await self.show_survey_ready_users()
            else:
                print("❌ Invalid choice. Try again.")
    
    async def show_all_users(self):
        """Show all users."""
        users = await self.find_users()
        
        if not users:
            print("\n📭 No users found")
            return
        
        print(f"\n👥 Found users: {len(users)}")
        print("-" * 80)
        print(f"{'ID':>12} | {'Role':>8} | {'Completed':>10} | {'Survey':>15} | {'Ratings':>7}")
        print("-" * 80)
        
        for user in users:
            user_id = user['user_id']
            role = user['role'] or 'none'
            completed = user['completed_cases']
            invite_status = "sent" if user['invite_sent'] else "no"
            ratings = user['ratings_given']
            
            print(f"{user_id:>12} | {role:>8} | {completed:>10} | {invite_status:>15} | {ratings:>7}")
    
    async def show_user_info(self):
        """Show info for specific user."""
        try:
            user_id = int(input("\nEnter user ID: ").strip())
            await self.show_user_details(user_id)
        except ValueError:
            print("❌ User ID must be a number")
    
    async def reset_user_stats(self, include_ratings: bool):
        """Reset user statistics."""
        try:
            user_id = int(input("\nEnter user ID to reset: ").strip())
            
            # Show current stats
            await self.show_user_details(user_id)
            
            confirm = input(f"\n⚠️  Reset statistics for user {user_id}? (yes/no): ").strip().lower()
            if confirm == "yes":
                await self.reset_user(user_id, include_ratings)
            else:
                print("Operation cancelled")
                
        except ValueError:
            print("❌ User ID must be a number")
    
    async def show_survey_ready_users(self):
        """Show users ready to receive survey."""
        if not self.conn:
            return
        
        # Users with completed cases but no survey sent
        users = await self.conn.fetch("""
            SELECT cs.user_id, 
                   COUNT(DISTINCT cs.case_id) as completed_cases,
                   ri.sent_at as invite_sent
            FROM case_stats cs
            LEFT JOIN rating_invites ri ON cs.user_id = ri.user_id
            WHERE cs.stat = 'completed' AND cs.cnt > 0
            GROUP BY cs.user_id, ri.sent_at
            ORDER BY completed_cases DESC, cs.user_id
        """)
        
        ready_users = [u for u in users if not u['invite_sent']]
        already_invited = [u for u in users if u['invite_sent']]
        
        print(f"\n🎯 Users ready for survey: {len(ready_users)}")
        if ready_users:
            print("-" * 40)
            print(f"{'ID':>12} | {'Completed cases':>15}")
            print("-" * 40)
            for user in ready_users:
                print(f"{user['user_id']:>12} | {user['completed_cases']:>15}")
        
        print(f"\n📧 Users who already received survey: {len(already_invited)}")
        if already_invited:
            print("-" * 60)
            print(f"{'ID':>12} | {'Completed cases':>15} | {'Survey sent':>20}")
            print("-" * 60)
            for user in already_invited:
                invite_date = user['invite_sent'].strftime('%Y-%m-%d %H:%M')
                print(f"{user['user_id']:>12} | {user['completed_cases']:>15} | {invite_date:>20}")


async def main():
    helper = TestHelper()
    
    if not await helper.connect():
        return
    
    try:
        await helper.show_menu()
    finally:
        await helper.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
