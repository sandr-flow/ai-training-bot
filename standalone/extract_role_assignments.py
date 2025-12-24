#!/usr/bin/env python3
"""
Извлечение ID пользователей, получивших заданную роль в указанные даты/диапазоне дат.

Использование (примеры):
    python standalone/extract_role_assignments.py --role admin --date 2025-11-01 --date 2025-11-03
    python standalone/extract_role_assignments.py --role user --from 2025-11-01 --to 2025-11-07 --csv out.csv
    python standalone/extract_role_assignments.py --role moderator --distinct

Требования:
    - Переменная окружения DATABASE_URL (.env поддерживается)
    - Postgres, таблица authorized_users(user_id, role, created_at)

Параметры:
    --role       Роль для фильтрации (можно повторять флаг несколько раз)
    --date       Конкретная дата YYYY-MM-DD (можно повторять флаг)
    --from, --to Диапазон дат (включительно) YYYY-MM-DD
    --csv        Путь к CSV-файлу для сохранения результата (по умолчанию вывод в stdout)
    --distinct   Возвращать уникальные user_id
"""

import sys
import os
import asyncio
from pathlib import Path
from typing import List, Optional, Set, Tuple
import argparse
import csv
from datetime import datetime, date

# Добавляем корень проекта в PYTHONPATH
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import asyncpg  # type: ignore
from dotenv import load_dotenv  # type: ignore
from app.services.auth import normalize_db_url  # type: ignore

load_dotenv()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Извлекает user_id из authorized_users по роли и датам"
    )
    parser.add_argument(
        "--role",
        action="append",
        required=True,
        help="Роль для фильтрации (можно указывать несколько раз)",
    )
    parser.add_argument(
        "--date",
        action="append",
        help="Дата YYYY-MM-DD (можно указывать несколько раз)",
    )
    parser.add_argument("--from", dest="date_from", help="Начальная дата YYYY-MM-DD")
    parser.add_argument("--to", dest="date_to", help="Конечная дата YYYY-MM-DD")
    parser.add_argument(
        "--csv",
        dest="csv_path",
        help="Путь к CSV-файлу для сохранения результата",
    )
    parser.add_argument(
        "--distinct",
        action="store_true",
        help="Возвращать уникальные user_id",
    )
    return parser.parse_args()


def _parse_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError(f"Некорректная дата: {value}. Ожидается YYYY-MM-DD")


def validate_dates(args: argparse.Namespace) -> Tuple[Optional[Set[date]], Optional[date], Optional[date]]:
    dates_set: Optional[Set[date]] = None
    if args.date:
        dates_set = { _parse_date(d) for d in args.date }

    date_from = _parse_date(args.date_from) if args.date_from else None
    date_to = _parse_date(args.date_to) if args.date_to else None

    if dates_set and (date_from or date_to):
        raise SystemExit("Нельзя одновременно использовать --date и --from/--to. Выберите один способ.")

    if (date_from and not date_to) or (date_to and not date_from):
        raise SystemExit("Для диапазона укажите оба параметра: --from и --to.")

    if date_from and date_to and date_from > date_to:
        raise SystemExit("--from не может быть больше, чем --to.")

    return dates_set, date_from, date_to


async def fetch_user_ids(
    conn: asyncpg.Connection,
    roles: List[str],
    dates: Optional[Set[date]] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    distinct: bool = False,
) -> List[int]:
    # Базовый запрос к таблице authorized_users
    # created_at предполагается в UTC; фильтруем по дате (DATE(created_at))
    select_expr = "DISTINCT user_id" if distinct else "user_id"
    sql = f"""
        SELECT {select_expr}
        FROM authorized_users
        WHERE role = ANY($1)
    """
    params: List[object] = [roles]

    if dates:
        # Набор конкретных дат
        sql += " AND DATE(created_at) = ANY($2)"
        params.append(list(dates))
    elif date_from and date_to:
        sql += " AND DATE(created_at) BETWEEN $2 AND $3"
        params.extend([date_from, date_to])
    else:
        # Если даты не заданы — выбираем всех с данной ролью
        pass

    sql += " ORDER BY user_id"

    rows = await conn.fetch(sql, *params)
    return [int(r[0]) for r in rows]


async def main() -> None:
    args = parse_args()
    roles = args.role

    if not roles:
        raise SystemExit("Укажите хотя бы одну роль при помощи --role")

    dates_set, date_from, date_to = validate_dates(args)

    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise SystemExit("DATABASE_URL не задана. Укажите в .env или окружении.")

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
            # Сохраняем в CSV (одна колонка user_id)
            with open(args.csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["user_id"])  # header
                for uid in user_ids:
                    writer.writerow([uid])
            print(f"✅ Сохранено {len(user_ids)} ID в {args.csv_path}")
        else:
            # Выводим в stdout по одному на строку
            for uid in user_ids:
                print(uid)
            if not user_ids:
                print("(пусто)", file=sys.stderr)
    except asyncpg.PostgresConnectionError as e:
        raise SystemExit(f"Не удалось подключиться к БД: {e}")
    except Exception as e:
        raise SystemExit(f"Ошибка: {e}")
    finally:
        if conn:
            await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
