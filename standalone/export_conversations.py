#!/usr/bin/env python3
"""
Export user conversation history from DB to files.

Script is safe for parallel execution with main bot - uses READ operations only.

Usage:
    python standalone/export_conversations.py [options]

Options:
    --user-id USER_ID       Export for specific user only
    --provider PROVIDER     Filter by provider type (openai, gemini, etc)
    --output-dir DIR        Output directory (default: ./exports/conversations)
    --format FORMAT         Output format: json, txt, both (default: both)
    --date-from DATE        Start date (YYYY-MM-DD)
    --date-to DATE          End date (YYYY-MM-DD)
    --include-active        Include active (unfinished) sessions
    --include-finished      Include finished sessions (default: True)

Examples:
    # Export all dialogues
    python standalone/export_conversations.py

    # Export for specific user
    python standalone/export_conversations.py --user-id 123456789

    # Export only finished dialogues for November 2024
    python standalone/export_conversations.py --date-from 2024-11-01 --date-to 2024-11-30

    # Export in JSON format only
    python standalone/export_conversations.py --format json
"""

import asyncio
import asyncpg
import json
import os
import argparse
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional
from collections import defaultdict

from dotenv import load_dotenv
from pydantic_settings import BaseSettings
from pydantic import Field


load_dotenv()


class ExportSettings(BaseSettings):
    DATABASE_URL: str = Field(...)
    
    model_config = {
        'env_file': '.env',
        'case_sensitive': False,
        'extra': 'ignore',
    }


def normalize_db_url(database_url: str) -> str:
    """Normalize URL for asyncpg."""
    if database_url.startswith("postgresql+asyncpg://"):
        return database_url.replace("postgresql+asyncpg://", "postgresql://")
    return database_url


def format_datetime(dt) -> str:
    """Formats datetime to readable format."""
    if dt is None:
        return "N/A"
    if hasattr(dt, 'strftime'):
        return dt.strftime("%Y-%m-%d %H:%M:%S UTC")
    return str(dt)


class ConversationExporter:
    def __init__(self, output_dir: str = "./exports/conversations"):
        self.settings = ExportSettings()
        self.conn: Optional[asyncpg.Connection] = None
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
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
    
    async def get_conversations(
        self,
        user_id: Optional[int] = None,
        provider_type: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        include_active: bool = False,
        include_finished: bool = True,
    ) -> List[Dict[str, Any]]:
        """
        Gets conversations from DB with filtering.
        
        Returns:
            List of conversation records
        """
        query = """
        SELECT 
            id,
            user_id,
            provider_type,
            role,
            content,
            metadata,
            created_at,
            finished_at
        FROM conversations
        WHERE 1=1
        """
        
        params = []
        param_idx = 1
        
        # User ID filter
        if user_id is not None:
            query += f" AND user_id = ${param_idx}"
            params.append(user_id)
            param_idx += 1
        
        # Provider type filter
        if provider_type:
            query += f" AND provider_type = ${param_idx}"
            params.append(provider_type)
            param_idx += 1
        
        # Date filters
        if date_from:
            query += f" AND created_at >= ${param_idx}"
            # Convert string to datetime object for asyncpg
            params.append(datetime.strptime(f"{date_from} 00:00:00", "%Y-%m-%d %H:%M:%S"))
            param_idx += 1
        
        if date_to:
            query += f" AND created_at <= ${param_idx}"
            # Convert string to datetime object for asyncpg
            params.append(datetime.strptime(f"{date_to} 23:59:59", "%Y-%m-%d %H:%M:%S"))
            param_idx += 1
        
        # Status filter (active/finished)
        status_conditions = []
        if include_active:
            status_conditions.append("finished_at IS NULL")
        if include_finished:
            status_conditions.append("finished_at IS NOT NULL")
        
        if status_conditions:
            query += f" AND ({' OR '.join(status_conditions)})"
        
        query += " ORDER BY user_id, provider_type, created_at ASC"
        
        print(f"📊 Executing DB query...")
        rows = await self.conn.fetch(query, *params)
        
        conversations = []
        for row in rows:
            conversations.append({
                'id': row['id'],
                'user_id': row['user_id'],
                'provider_type': row['provider_type'],
                'role': row['role'],
                'content': row['content'],
                'metadata': json.loads(row['metadata']) if row['metadata'] else {},
                'created_at': row['created_at'],
                'finished_at': row['finished_at'],
            })
        
        print(f"✅ Retrieved {len(conversations)} messages")
        return conversations
    
    def group_conversations(self, conversations: List[Dict[str, Any]]) -> Dict[int, Dict[str, List[Dict[str, Any]]]]:
        """
        Groups conversations by user and provider.
        
        Returns:
            {user_id: {provider_type: [messages]}}
        """
        grouped = defaultdict(lambda: defaultdict(list))
        
        for conv in conversations:
            user_id = conv['user_id']
            provider = conv['provider_type']
            grouped[user_id][provider].append(conv)
        
        return dict(grouped)
    
    def export_to_json(self, user_id: int, provider: str, messages: List[Dict[str, Any]]):
        """Exports dialogue to JSON format."""
        filename = self.output_dir / f"user_{user_id}_{provider}.json"
        
        export_data = {
            'user_id': user_id,
            'provider_type': provider,
            'total_messages': len(messages),
            'export_timestamp': datetime.now(timezone.utc).isoformat(),
            'conversations': []
        }
        
        # Group by session (by finished_at)
        current_session = []
        sessions = []
        
        for msg in messages:
            current_session.append({
                'id': msg['id'],
                'role': msg['role'],
                'content': msg['content'],
                'metadata': msg['metadata'],
                'created_at': format_datetime(msg['created_at']),
                'finished_at': format_datetime(msg['finished_at']),
            })
            
            # If message is finished, start new session
            if msg['finished_at'] is not None:
                sessions.append({
                    'session_start': format_datetime(current_session[0]['created_at']) if current_session else None,
                    'session_end': format_datetime(msg['finished_at']),
                    'messages': current_session.copy()
                })
                current_session = []
        
        # Add unfinished session if exists
        if current_session:
            sessions.append({
                'session_start': format_datetime(current_session[0]['created_at']) if current_session else None,
                'session_end': 'Active',
                'messages': current_session
            })
        
        export_data['conversations'] = sessions
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, ensure_ascii=False, indent=2)
        
        print(f"  📄 JSON: {filename}")
    
    def export_to_text(self, user_id: int, provider: str, messages: List[Dict[str, Any]]):
        """Exports dialogue to text format."""
        filename = self.output_dir / f"user_{user_id}_{provider}.txt"
        
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(f"=" * 80 + "\n")
            f.write(f"CONVERSATION HISTORY\n")
            f.write(f"=" * 80 + "\n\n")
            f.write(f"User ID: {user_id}\n")
            f.write(f"Provider: {provider}\n")
            f.write(f"Total messages: {len(messages)}\n")
            f.write(f"Export date: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}\n")
            f.write(f"\n" + "=" * 80 + "\n\n")
            
            current_session_num = 1
            last_finished_at = None
            
            for i, msg in enumerate(messages, 1):
                # Start of new session
                if last_finished_at is not None and msg['finished_at'] != last_finished_at:
                    current_session_num += 1
                    f.write(f"\n{'─' * 80}\n")
                    f.write(f"SESSION #{current_session_num}\n")
                    f.write(f"{'─' * 80}\n\n")
                
                # If this is the first message
                if i == 1:
                    f.write(f"SESSION #{current_session_num}\n")
                    f.write(f"{'─' * 80}\n\n")
                
                # Format role
                role_display = {
                    'user': '👤 USER',
                    'assistant': '🤖 ASSISTANT',
                    'system': '⚙️ SYSTEM'
                }.get(msg['role'], msg['role'].upper())
                
                f.write(f"[{format_datetime(msg['created_at'])}] {role_display}:\n")
                f.write(f"{msg['content']}\n")
                
                # Metadata if present
                if msg['metadata']:
                    f.write(f"\n  📎 Metadata: {json.dumps(msg['metadata'], ensure_ascii=False)}\n")
                
                f.write(f"\n")
                
                last_finished_at = msg['finished_at']
            
            # Status of the last session
            if messages:
                last_msg = messages[-1]
                if last_msg['finished_at']:
                    f.write(f"\n✅ Session finished: {format_datetime(last_msg['finished_at'])}\n")
                else:
                    f.write(f"\n⏳ Session active\n")
        
        print(f"  📝 TXT: {filename}")
    
    async def export_all(
        self,
        user_id: Optional[int] = None,
        provider_type: Optional[str] = None,
        output_format: str = "both",
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        include_active: bool = False,
        include_finished: bool = True,
    ):
        """Exports all conversations with filters."""
        print(f"\n🚀 Starting conversations export")
        print(f"📁 Output dir: {self.output_dir.absolute()}")
        print(f"📋 Format: {output_format}")
        
        if user_id:
            print(f"👤 User filter: {user_id}")
        if provider_type:
            print(f"🔧 Provider filter: {provider_type}")
        if date_from:
            print(f"📅 From date: {date_from}")
        if date_to:
            print(f"📅 To date: {date_to}")
        
        print()
        
        # Get conversations
        conversations = await self.get_conversations(
            user_id=user_id,
            provider_type=provider_type,
            date_from=date_from,
            date_to=date_to,
            include_active=include_active,
            include_finished=include_finished,
        )
        
        if not conversations:
            print("⚠️ No conversations found")
            return
        
        # Group by user and provider
        grouped = self.group_conversations(conversations)
        
        print(f"\n📊 Users found: {len(grouped)}")
        
        # Export
        total_files = 0
        for uid, providers in grouped.items():
            for provider, messages in providers.items():
                print(f"\n👤 User {uid} | {provider} ({len(messages)} messages)")
                
                if output_format in ['json', 'both']:
                    self.export_to_json(uid, provider, messages)
                    total_files += 1
                
                if output_format in ['txt', 'both']:
                    self.export_to_text(uid, provider, messages)
                    total_files += 1
        
        print(f"\n✅ Export completed! Files created: {total_files}")
        print(f"📁 Files saved in: {self.output_dir.absolute()}")


async def main():
    parser = argparse.ArgumentParser(
        description="Export user conversation history from DB",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    
    parser.add_argument('--user-id', type=int, help='Export for specific user only')
    parser.add_argument('--provider', type=str, help='Filter by provider type')
    parser.add_argument('--output-dir', type=str, default='./exports/conversations', help='Directory for saving')
    parser.add_argument('--format', type=str, choices=['json', 'txt', 'both'], default='both', help='Output format')
    parser.add_argument('--date-from', type=str, help='Start date (YYYY-MM-DD)')
    parser.add_argument('--date-to', type=str, help='End date (YYYY-MM-DD)')
    parser.add_argument('--include-active', action='store_true', help='Include active (unfinished) sessions')
    parser.add_argument('--no-finished', action='store_true', help='Exclude finished sessions')
    
    args = parser.parse_args()
    
    exporter = ConversationExporter(output_dir=args.output_dir)
    
    try:
        await exporter.connect()
        await exporter.export_all(
            user_id=args.user_id,
            provider_type=args.provider,
            output_format=args.format,
            date_from=args.date_from,
            date_to=args.date_to,
            include_active=args.include_active,
            include_finished=not args.no_finished,
        )
    finally:
        await exporter.disconnect()


if __name__ == '__main__':
    asyncio.run(main())
