#!/usr/bin/env python3
"""
Extraction of user IDs who received a specific role on specified dates/date range.

Usage (examples):
    python standalone/extract_role_assignments.py --role admin --date 2025-11-01 --date 2025-11-03
    python standalone/extract_role_assignments.py --role user --from 2025-11-01 --to 2025-11-07 --csv out.csv
    python standalone/extract_role_assignments.py --role moderator --distinct

Requirements:
    - Environment variable DATABASE_URL (.env supported)
    - Postgres, table authorized_users(user_id, role, created_at)

Parameters:
    --role       Role for filtering (flag can be repeated)
    --date       Specific date YYYY-MM-DD (flag can be repeated)
    --from, --to Date range (inclusive) YYYY-MM-DD
    --csv        Path to CSV file to save result (default output to stdout)
    --distinct   Return unique user_ids
"""

import sys
import os
import asyncio
from pathlib import Path
from typing import List, Optional, Set, Tuple
import argparse
import csv
from datetime import datetime, date

# Add project root to PYTHONPATH
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import asyncpg  # type: ignore
from dotenv import load_dotenv  # type: ignore
from app.services.auth import normalize_db_url  # type: ignore

load_dotenv()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract user_ids from authorized_users by role and dates"
    )
    parser.add_argument(
        "--role",
        action="append",
        required=True,
        help="Role for filtering (can be specified multiple times)",
    )
    parser.add_argument(
        "--date",
        action="append",
        help="Date YYYY-MM-DD (can be specified multiple times)",
    )
    parser.add_argument("--from", dest="date_from", help="Start date YYYY-MM-DD")
    parser.add_argument("--to", dest="date_to", help="End date YYYY-MM-DD")
    parser.add_argument(
        "--csv",
        dest="csv_path",
        help="Path to CSV file for saving result",
    )
    parser.add_argument(
        "--distinct",
        action="store_true",
        help="Return unique user_ids",
    )
    return parser.parse_args()


def _parse_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError(f"Invalid date: {value}. Expected YYYY-MM-DD")


def validate_dates(args: argparse.Namespace) -> Tuple[Optional[Set[date]], Optional[date], Optional[date]]:
    dates_set: Optional[Set[date]] = None
    if args.date:
        dates_set = { _parse_date(d) for d in args.date }

    date_from = _parse_date(args.date_from) if args.date_from else None
    date_to = _parse_date(args.date_to) if args.date_to else None

    if dates_set and (date_from or date_to):
        raise SystemExit("Cannot use --date and --from/--to simultaneously. Choose one method.")

    if (date_from and not date_to) or (date_to and not date_from):
        raise SystemExit("For range, specify both parameters: --from and --to.")

    if date_from and date_to and date_from > date_to:
        raise SystemExit("--from cannot be greater than --to.")

    return dates_set, date_from, date_to


async def fetch_user_ids(
    conn: asyncpg.Connection,
    roles: List[str],
    dates: Optional[Set[date]] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    distinct: bool = False,
) -> List[int]:
    # Basic query to authorized_users table
    # created_at is assumed to be in UTC; filter by date (DATE(created_at))
    select_expr = "DISTINCT user_id" if distinct else "user_id"
    sql = f"""
        SELECT {select_expr}
        FROM authorized_users
        WHERE role = ANY($1)
    """
    params: List[object] = [roles]

    if dates:
        # Set of specific dates
        sql += " AND DATE(created_at) = ANY($2)"
        params.append(list(dates))
    elif date_from and date_to:
        sql += " AND DATE(created_at) BETWEEN $2 AND $3"
        params.extend([date_from, date_to])
    else:
        # If dates not specified — select all with given role
        pass

    sql += " ORDER BY user_id"

    rows = await conn.fetch(sql, *params)
    return [int(r[0]) for r in rows]


async def main() -> None:
    args = parse_args()
    roles = args.role

    if not roles:
        raise SystemExit("Specify at least one role using --role")

    dates_set, date_from, date_to = validate_dates(args)

    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise SystemExit("DATABASE_URL not set. Specify in .env or environment.")

    conn: Optional[asyncpg.Connection] = None
    try:
        url = normalize_db_url(database_url)
        conn = await asyncpg.connect(url, timeout=10)
        user_ids = await fetch_user_ids(
            conn,
            roles=roles,
            dates=dates_set,
            date_from=date_from,
            date_to=date_to,
            distinct=args.distinct,
        )

        if args.csv_path:
            # Save to CSV (one column user_id)
            with open(args.csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["user_id"])  # header
                for uid in user_ids:
                    writer.writerow([uid])
            print(f"✅ Saved {len(user_ids)} IDs to {args.csv_path}")
        else:
            # Output to stdout one per line
            for uid in user_ids:
                print(uid)
            if not user_ids:
                print("(empty)", file=sys.stderr)
    except asyncpg.PostgresConnectionError as e:
        raise SystemExit(f"Failed to connect to DB: {e}")
    except Exception as e:
        raise SystemExit(f"Error: {e}")
    finally:
        if conn:
            await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
