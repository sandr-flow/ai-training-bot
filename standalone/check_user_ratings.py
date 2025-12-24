import asyncio
import asyncpg
import os
from dotenv import load_dotenv

load_dotenv()

async def main():
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        print("DATABASE_URL not set")
        return
        
    if db_url.startswith("postgresql+asyncpg://"):
        db_url = db_url.replace("postgresql+asyncpg://", "postgresql://")
        
    conn = await asyncpg.connect(db_url)
    try:
        user_id = 392778143
        print(f"--- Результаты опроса для пользователя {user_id} ---\n")
        
        # Рейтинги
        print("📊 Оценки:")
        rows = await conn.fetch("SELECT question, rating, updated_at FROM bot_ratings WHERE user_id = $1", user_id)
        if rows:
            for row in rows:
                print(f"  - {row['question']}: {row['rating']} (обновлено: {row['updated_at']})")
        else:
            print("  Нет оценок.")
            
        print("\n💬 Комментарии:")
        # Комментарии
        rows = await conn.fetch("SELECT comment, created_at FROM rating_comments WHERE user_id = $1 ORDER BY created_at DESC", user_id)
        if rows:
            for row in rows:
                print(f"  - [{row['created_at']}] {row['comment']}")
        else:
            print("  Нет комментариев.")
            
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(main())
