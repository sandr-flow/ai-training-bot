#!/usr/bin/env python3
"""
Deleting statistics for specified case_ids from case_stats table.

Usage:
  python standalone/cleanup_case_stats.py ai_demo another_case
  python standalone/cleanup_case_stats.py --yes ai_demo another_case   # without confirmation
  python standalone/cleanup_case_stats.py --show ai_demo another_case  # show count to delete only
"""

import asyncio
import sys
import os
from pathlib import Path
from typing import List

# Add project root to PYTHONPATH
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import asyncpg
from dotenv import load_dotenv
from app.services.auth import normalize_db_url


load_dotenv()


def _get_database_url() -> str | None:
    return os.getenv("DATABASE_URL")


async def delete_case_stats(case_ids: List[str]) -> int:
    """Deletes records from case_stats for specified case_ids. Returns number of deleted rows."""
    database_url = _get_database_url()
    if not database_url:
        print("❌ DATABASE_URL not set in .env file")
        return 0

    url = normalize_db_url(database_url)

    conn: asyncpg.Connection | None = None
    try:
        conn = await asyncpg.connect(url, timeout=10)

        # Count how many will be deleted
        to_delete = await conn.fetchval(
            """
            SELECT COUNT(*)
            FROM case_stats
            WHERE case_id = ANY($1::text[])
            """,
            case_ids,
        )

        if to_delete == 0:
            print("ℹ️  No records found for deletion")
            return 0

        result = await conn.execute(
            """
            DELETE FROM case_stats
            WHERE case_id = ANY($1::text[])
            """,
            case_ids,
        )
        # asyncpg returns string like "DELETE <n>"
        deleted = int(result.split()[-1]) if result else 0
        return deleted
    finally:
        if conn:
            await conn.close()


async def count_case_stats(case_ids: List[str]) -> int:
    database_url = _get_database_url()
    if not database_url:
        print("❌ DATABASE_URL not set in .env file")
        return 0
    url = normalize_db_url(database_url)
    conn: asyncpg.Connection | None = None
    try:
        conn = await asyncpg.connect(url, timeout=10)
        return await conn.fetchval(
            """
            SELECT COUNT(*)
            FROM case_stats
            WHERE case_id = ANY($1::text[])
            """,
            case_ids,
        )
    finally:
        if conn:
            await conn.close()


def print_usage() -> None:
    print(
        """
Deleting statistics for specified case_ids from case_stats table.

Usage:
  python standalone/cleanup_case_stats.py ai_demo another_case
  python standalone/cleanup_case_stats.py --yes ai_demo another_case   # without confirmation
  python standalone/cleanup_case_stats.py --show ai_demo another_case  # show count to delete only
""".strip()
    )


async def main() -> None:
    args = [a for a in sys.argv[1:] if a.strip()]
    if not args:
        print_usage()
        return

    confirm = True
    show_only = False
    if "--yes" in args:
        confirm = False
        args.remove("--yes")
    if "--show" in args:
        show_only = True
        args.remove("--show")

    case_ids = args
    if not case_ids:
        print("❌ case_ids not specified")
        print_usage()
        return

    total = await count_case_stats(case_ids)
    print(f"📊 Found records to delete: {total}")
    if show_only or total == 0:
        return

    if confirm:
        answer = input(
            f"⚠️  Delete {total} records from case_stats for case_id={case_ids}? (yes/no): "
        ).strip().lower()
        if answer != "yes":
            print("Operation cancelled")
            return

    deleted = await delete_case_stats(case_ids)
    print(f"✅ Deleted records: {deleted}")


if __name__ == "__main__":
    asyncio.run(main())
