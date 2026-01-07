#!/usr/bin/env python3
"""
Periodic statistics export from DB to Google Sheets.

Environment requirements (.env):
  - DATABASE_URL=postgresql+asyncpg://...
  - ONE of the service account authentication options:
      - GSPREAD_SERVICE_ACCOUNT_FILE=./gsa.json         (path to JSON key)
      - GSPREAD_SERVICE_ACCOUNT_JSON={...}               (JSON string)
      - GSPREAD_SERVICE_ACCOUNT_JSON_B64=base64(...)     (same JSON in base64)
  - GSHEETS_SPREADSHEET_ID=...              (ID of existing sheet, optional)
  - GSHEETS_SPREADSHEET_NAME=EMCO Stats     (sheet name if ID not set)
  - GSHEETS_ALLOW_CREATE=true               (allow auto-creation if missing, optional)
  - EXPORT_INTERVAL_SECONDS=900             (interval in seconds)

Sheets:
  - Summary
  - UsersByRole
  - RatingsByQuestion
  - CaseStatistics
  - TableStats
  - UserComments
  - UserStatistics
"""

import asyncio
import os
import sys
import json
import base64
from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Dict, List

from dotenv import load_dotenv
from pydantic_settings import BaseSettings
from pydantic import Field

import gspread
from gspread.exceptions import SpreadsheetNotFound
from google.oauth2.service_account import Credentials

# Ensure project root is in sys.path
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# Local reuse of existing analyzer
from standalone.db_analyzer import DatabaseAnalyzer


load_dotenv()


class ExportSettings(BaseSettings):
    DATABASE_URL: str = Field(...)
    GSPREAD_SERVICE_ACCOUNT_FILE: str | None = Field(default=None)
    GSPREAD_SERVICE_ACCOUNT_JSON: str | None = Field(default=None)
    GSPREAD_SERVICE_ACCOUNT_JSON_B64: str | None = Field(default=None)
    GSHEETS_SPREADSHEET_ID: str | None = Field(default=None)
    GSHEETS_SPREADSHEET_NAME: str = Field(...)
    EXPORT_INTERVAL_SECONDS: int = Field(900)
    GSHEETS_SHARE_WITH: str | None = Field(default=None, description="Email to share the sheet with (optional)")
    GSHEETS_ALLOW_CREATE: bool = Field(default=True)

    model_config = {
        'env_file': '.env',
        'case_sensitive': False,
        'extra': 'ignore',
    }


SHEET_TITLES = {
    'summary': 'Summary',
    'users_by_role': 'UsersByRole',
    'ratings_by_question': 'RatingsByQuestion',
    'case_statistics': 'CaseStatistics',
    'table_stats': 'TableStats',
    'user_comments': 'UserComments',
    'user_statistics': 'UserStatistics',
}


def _ensure_worksheet(spreadsheet: gspread.Spreadsheet, title: str) -> gspread.Worksheet:
    try:
        return spreadsheet.worksheet(title)
    except gspread.WorksheetNotFound:
        return spreadsheet.add_worksheet(title=title, rows=100, cols=20)


def _clear_and_update(ws: gspread.Worksheet, rows: List[List[Any]]) -> None:
    ws.clear()
    if not rows:
        return
    ws.update(rows, value_input_option='RAW')


def _format_summary_rows(now_iso: str, db_size_info: Dict[str, Any], agg: Dict[str, Any]) -> List[List[Any]]:
    rows: List[List[Any]] = [
        ['Generation Time', now_iso],
        ['Database Size', db_size_info.get('database_size', '')],
        [],
    ]

    users_by_role = agg.get('users_by_role', {})
    rows.append(['Users by Role:'])
    rows.append(['Role', 'Count'])
    for role, cnt in users_by_role.items():
        rows.append([role, cnt])
    rows.append([])

    activity = agg.get('user_activity', {})
    if activity:
        rows.append(['User Activity:'])
        rows.append(['Total Active Users', activity.get('total_active_users', 0)])
        rows.append(['Users with Ratings', activity.get('users_with_ratings', 0)])
        rows.append(['Users with Case Activity', activity.get('users_with_case_activity', 0)])
    return rows


def _format_users_by_role_rows(agg: Dict[str, Any]) -> List[List[Any]]:
    rows: List[List[Any]] = [['Role', 'Count']]
    for role, cnt in agg.get('users_by_role', {}).items():
        rows.append([role, cnt])
    return rows


def _format_ratings_by_question_rows(agg: Dict[str, Any]) -> List[List[Any]]:
    rows: List[List[Any]] = [['Question', 'Total Responses', 'Average Rating', 'Min', 'Max']]
    for item in agg.get('ratings_by_question', []):
        rows.append([
            item.get('question', ''),
            item.get('total_responses', 0),
            item.get('average_rating', 0),
            item.get('min_rating', 0),
            item.get('max_rating', 0),
        ])
    return rows


def _format_case_statistics_rows(agg: Dict[str, Any]) -> List[List[Any]]:
    rows: List[List[Any]] = [['Case', 'Stat Type', 'Unique Users', 'Total Occurrences']]
    for item in agg.get('case_statistics', []):
        rows.append([
            item.get('case_id', ''),
            item.get('stat_type', ''),
            item.get('unique_users', 0),
            item.get('total_occurrences', 0),
        ])
    return rows


def _format_table_stats_rows(table_stats: Dict[str, Any]) -> List[List[Any]]:
    rows: List[List[Any]] = [['Table', 'Exists', 'Record Count']]
    for table_name, info in table_stats.items():
        exists = info.get('exists', True)
        rows.append([table_name, 'Yes' if exists else 'No', info.get('row_count', 0) if exists else 0])
    return rows


def _format_user_comments_rows(comments: List[Dict[str, Any]]) -> List[List[Any]]:
    rows: List[List[Any]] = [['User (ID)', 'Comment', 'Date/Time']]
    for row in comments:
        rows.append([
            row.get('user_id', ''),
            row.get('comment', ''),
            row.get('created_at', ''),
        ])
    return rows


def _format_user_statistics_rows(user_stats: List[Dict[str, Any]]) -> List[List[Any]]:
    """Formats detailed user statistics."""
    rows: List[List[Any]] = [[
        'ID', 'Username', 'First Name', 'Last Name', 'Role', 'Registration Date',
        'career_dialog (started)', 'career_dialog (completed)',
        'fb_employee (started)', 'fb_employee (completed)',
        'fb_peer (started)', 'fb_peer (completed)',
        'Took Survey', 'Ratings Count', 'Avg Rating', 'Last Rating',
        'Invite Sent', 'Invite Date',
        'Comments Count', 'Last Comment'
    ]]
    
    for user in user_stats:
        rows.append([
            user.get('user_id', 'n/a'),
            user.get('username', 'n/a'),
            user.get('first_name', 'n/a'),
            user.get('last_name', 'n/a'),
            user.get('role', 'n/a'),
            user.get('created_at', 'n/a'),
            user.get('career_dialog_started', 0),
            user.get('career_dialog_completed', 0),
            user.get('fb_employee_started', 0),
            user.get('fb_employee_completed', 0),
            user.get('fb_peer_started', 0),
            user.get('fb_peer_completed', 0),
            'Yes' if user.get('has_ratings', False) else 'No',
            user.get('rating_count', 0),
            round(user.get('avg_rating', 0), 2) if user.get('avg_rating') else 0,
            user.get('last_rating_date', 'n/a'),
            'Yes' if user.get('invite_sent', False) else 'No',
            user.get('invite_sent_at', 'n/a'),
            user.get('comment_count', 0),
            user.get('last_comment_date', 'n/a'),
        ])
    
    return rows


async def _export_once(settings: ExportSettings) -> None:
    analyzer = DatabaseAnalyzer()
    await analyzer.connect()
    try:
        db_size = await analyzer.get_database_size()
        table_stats = await analyzer.get_table_statistics()
        agg = await analyzer.get_aggregated_statistics()
        # User comments
        comments_query = """
        SELECT user_id, comment, to_char(created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS UTC') as created_at
        FROM rating_comments
        ORDER BY created_at DESC
        """
        comments_rows = await analyzer.conn.fetch(comments_query)  # type: ignore[attr-defined]
        user_comments: List[Dict[str, Any]] = [dict(r) for r in comments_rows]
        
        # Detailed user statistics
        user_stats_query = """
        WITH user_case_stats AS (
            SELECT 
                user_id,
                SUM(CASE WHEN case_id = 'career_dialog' AND stat = 'started' THEN cnt ELSE 0 END) as career_dialog_started,
                SUM(CASE WHEN case_id = 'career_dialog' AND stat IN ('completed', 'out_of_moves') THEN cnt ELSE 0 END) as career_dialog_completed,
                SUM(CASE WHEN case_id = 'fb_employee' AND stat = 'started' THEN cnt ELSE 0 END) as fb_employee_started,
                SUM(CASE WHEN case_id = 'fb_employee' AND stat IN ('completed', 'out_of_moves') THEN cnt ELSE 0 END) as fb_employee_completed,
                SUM(CASE WHEN case_id = 'fb_peer' AND stat = 'started' THEN cnt ELSE 0 END) as fb_peer_started,
                SUM(CASE WHEN case_id = 'fb_peer' AND stat IN ('completed', 'out_of_moves') THEN cnt ELSE 0 END) as fb_peer_completed
            FROM case_stats
            GROUP BY user_id
        ),
        user_ratings AS (
            SELECT 
                user_id,
                COUNT(*) as rating_count,
                AVG(rating::float) as avg_rating,
                MAX(updated_at) as last_rating_date
            FROM bot_ratings
            GROUP BY user_id
        ),
        user_invites AS (
            SELECT 
                user_id,
                MIN(sent_at) as invite_sent_at
            FROM rating_invites
            GROUP BY user_id
        ),
        user_comment_stats AS (
            SELECT 
                user_id,
                COUNT(*) as comment_count,
                MAX(created_at) as last_comment_date
            FROM rating_comments
            GROUP BY user_id
        )
        SELECT 
            au.user_id,
            au.role,
            to_char(au.created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS UTC') as created_at,
            COALESCE(ucs.career_dialog_started, 0) as career_dialog_started,
            COALESCE(ucs.career_dialog_completed, 0) as career_dialog_completed,
            COALESCE(ucs.fb_employee_started, 0) as fb_employee_started,
            COALESCE(ucs.fb_employee_completed, 0) as fb_employee_completed,
            COALESCE(ucs.fb_peer_started, 0) as fb_peer_started,
            COALESCE(ucs.fb_peer_completed, 0) as fb_peer_completed,
            CASE WHEN ur.rating_count > 0 THEN true ELSE false END as has_ratings,
            COALESCE(ur.rating_count, 0) as rating_count,
            ur.avg_rating,
            to_char(ur.last_rating_date AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS UTC') as last_rating_date,
            CASE WHEN ui.invite_sent_at IS NOT NULL THEN true ELSE false END as invite_sent,
            to_char(ui.invite_sent_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS UTC') as invite_sent_at,
            COALESCE(ucom.comment_count, 0) as comment_count,
            to_char(ucom.last_comment_date AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS UTC') as last_comment_date
        FROM authorized_users au
        LEFT JOIN user_case_stats ucs ON au.user_id = ucs.user_id
        LEFT JOIN user_ratings ur ON au.user_id = ur.user_id
        LEFT JOIN user_invites ui ON au.user_id = ui.user_id
        LEFT JOIN user_comment_stats ucom ON au.user_id = ucom.user_id
        ORDER BY au.created_at DESC
        """
        user_stats_rows = await analyzer.conn.fetch(user_stats_query)  # type: ignore[attr-defined]
        user_statistics: List[Dict[str, Any]] = [dict(r) for r in user_stats_rows]
        
        
        # Try to get user data from Telegram (username, first_name, last_name)
        # Using direct HTTP requests to API to avoid conflict with deployed bot
        try:
            import aiohttp
            bot_token = os.getenv('BOT_TOKEN')
            if bot_token:
                async with aiohttp.ClientSession() as session:
                    for user in user_statistics:
                        try:
                            # Use getChat method directly via HTTP API
                            url = f"https://api.telegram.org/bot{bot_token}/getChat"
                            params = {"chat_id": user['user_id']}
                            async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                                if resp.status == 200:
                                    data = await resp.json()
                                    if data.get('ok'):
                                        chat = data.get('result', {})
                                        user['username'] = chat.get('username') or 'n/a'
                                        user['first_name'] = chat.get('first_name') or 'n/a'
                                        user['last_name'] = chat.get('last_name') or 'n/a'
                                    else:
                                        user['username'] = 'n/a'
                                        user['first_name'] = 'n/a'
                                        user['last_name'] = 'n/a'
                                else:
                                    user['username'] = 'n/a'
                                    user['first_name'] = 'n/a'
                                    user['last_name'] = 'n/a'
                        except Exception:
                            # If failed to get data, set n/a
                            user['username'] = 'n/a'
                            user['first_name'] = 'n/a'
                            user['last_name'] = 'n/a'
            else:
                # If token not found, set n/a for all
                for user in user_statistics:
                    user['username'] = 'n/a'
                    user['first_name'] = 'n/a'
                    user['last_name'] = 'n/a'
        except Exception as e:
            print(f"⚠️ Failed to get user data from Telegram: {e}")
            for user in user_statistics:
                user['username'] = 'n/a'
                user['first_name'] = 'n/a'
                user['last_name'] = 'n/a'
    finally:
        await analyzer.disconnect()

    # Form Credentials from file or JSON/BASE64 variables
    scopes = [
        'https://www.googleapis.com/auth/spreadsheets',
        'https://www.googleapis.com/auth/drive',
    ]
    creds: Credentials
    if settings.GSPREAD_SERVICE_ACCOUNT_JSON_B64:
        info_str = base64.b64decode(settings.GSPREAD_SERVICE_ACCOUNT_JSON_B64).decode('utf-8')
        info = json.loads(info_str)
        creds = Credentials.from_service_account_info(info, scopes=scopes)
    elif settings.GSPREAD_SERVICE_ACCOUNT_JSON:
        info = json.loads(settings.GSPREAD_SERVICE_ACCOUNT_JSON)
        creds = Credentials.from_service_account_info(info, scopes=scopes)
    elif settings.GSPREAD_SERVICE_ACCOUNT_FILE:
        creds = Credentials.from_service_account_file(settings.GSPREAD_SERVICE_ACCOUNT_FILE, scopes=scopes)
    else:
        raise ValueError("Authentication method not set: requires one of GSPREAD_SERVICE_ACCOUNT_FILE | _JSON | _JSON_B64")
    gc = gspread.authorize(creds)
    # Open spreadsheet by ID (if set), otherwise by name
    if settings.GSHEETS_SPREADSHEET_ID:
        sh = gc.open_by_key(settings.GSHEETS_SPREADSHEET_ID)
    else:
        try:
            sh = gc.open(settings.GSHEETS_SPREADSHEET_NAME)
        except SpreadsheetNotFound:
            if not settings.GSHEETS_ALLOW_CREATE:
                raise RuntimeError("Spreadsheet not found and auto-creation is disabled (GSHEETS_ALLOW_CREATE=false)")
            sh = gc.create(settings.GSHEETS_SPREADSHEET_NAME)
            if settings.GSHEETS_SHARE_WITH:
                try:
                    sh.share(settings.GSHEETS_SHARE_WITH, perm_type='user', role='writer')
                except Exception:
                    pass

    now_iso = datetime.now(timezone.utc).isoformat()

    # Summary
    ws_summary = _ensure_worksheet(sh, SHEET_TITLES['summary'])
    _clear_and_update(ws_summary, _format_summary_rows(now_iso, db_size, agg))

    # UsersByRole
    ws_users = _ensure_worksheet(sh, SHEET_TITLES['users_by_role'])
    _clear_and_update(ws_users, _format_users_by_role_rows(agg))

    # RatingsByQuestion
    ws_ratings = _ensure_worksheet(sh, SHEET_TITLES['ratings_by_question'])
    _clear_and_update(ws_ratings, _format_ratings_by_question_rows(agg))

    # CaseStatistics
    ws_cases = _ensure_worksheet(sh, SHEET_TITLES['case_statistics'])
    _clear_and_update(ws_cases, _format_case_statistics_rows(agg))

    # TableStats
    ws_tables = _ensure_worksheet(sh, SHEET_TITLES['table_stats'])
    _clear_and_update(ws_tables, _format_table_stats_rows(table_stats))

    # User comments
    ws_comments = _ensure_worksheet(sh, SHEET_TITLES['user_comments'])
    _clear_and_update(ws_comments, _format_user_comments_rows(user_comments))

    # User statistics (detailed)
    ws_user_stats = _ensure_worksheet(sh, SHEET_TITLES['user_statistics'])
    _clear_and_update(ws_user_stats, _format_user_statistics_rows(user_statistics))

    print(f"✅ Export to Google Sheets completed: {now_iso}")


async def main() -> None:
    settings = ExportSettings()
    interval = max(30, int(settings.EXPORT_INTERVAL_SECONDS))
    print(
        f"Starting exporter: every {interval} seconds to '{settings.GSHEETS_SPREADSHEET_NAME}'"
    )

    # First run immediately
    while True:
        try:
            await _export_once(settings)
        except Exception as e:
            print(f"❌ Export error: {e}")
        await asyncio.sleep(interval)


if __name__ == '__main__':
    asyncio.run(main())
