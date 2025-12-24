#!/usr/bin/env python3
"""
Экспорт истории диалогов пользователей из БД в файлы.

Скрипт безопасен для параллельной работы с основным ботом - использует только READ операции.

Использование:
    python standalone/export_conversations.py [опции]

Опции:
    --user-id USER_ID       Экспортировать только для конкретного пользователя
    --provider PROVIDER     Фильтр по типу провайдера (openai, gemini, etc)
    --output-dir DIR        Директория для сохранения (по умолчанию: ./exports/conversations)
    --format FORMAT         Формат вывода: json, txt, both (по умолчанию: both)
    --date-from DATE        Начальная дата (YYYY-MM-DD)
    --date-to DATE          Конечная дата (YYYY-MM-DD)
    --include-active        Включить активные (незавершенные) сессии
    --include-finished      Включить завершенные сессии (по умолчанию: True)

Примеры:
    # Экспорт всех диалогов
    python standalone/export_conversations.py

    # Экспорт для конкретного пользователя
    python standalone/export_conversations.py --user-id 123456789

    # Экспорт только завершенных диалогов за ноябрь 2024
    python standalone/export_conversations.py --date-from 2024-11-01 --date-to 2024-11-30

    # Экспорт только в JSON формате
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
    """Нормализуем URL для asyncpg"""
    if database_url.startswith("postgresql+asyncpg://"):
        return database_url.replace("postgresql+asyncpg://", "postgresql://")
    return database_url


def format_datetime(dt) -> str:
    """Форматирует datetime в читаемый формат"""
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
        """Подключение к базе данных"""
        url = normalize_db_url(self.settings.DATABASE_URL)
        print(f"🔗 Подключение к базе данных...")
        self.conn = await asyncpg.connect(url, timeout=30)
        print("✅ Подключение установлено")
    
    async def disconnect(self):
        """Отключение от базы данных"""
        if self.conn:
            await self.conn.close()
            print("🔌 Соединение закрыто")
    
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
        Получает диалоги из БД с фильтрацией.
        
        Returns:
            Список записей диалогов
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
        
        # Фильтр по user_id
        if user_id is not None:
            query += f" AND user_id = ${param_idx}"
            params.append(user_id)
            param_idx += 1
        
        # Фильтр по provider_type
        if provider_type:
            query += f" AND provider_type = ${param_idx}"
            params.append(provider_type)
            param_idx += 1
        
        # Фильтр по датам
        if date_from:
            query += f" AND created_at >= ${param_idx}"
            # Конвертируем строку в datetime объект для asyncpg
            params.append(datetime.strptime(f"{date_from} 00:00:00", "%Y-%m-%d %H:%M:%S"))
            param_idx += 1
        
        if date_to:
            query += f" AND created_at <= ${param_idx}"
            # Конвертируем строку в datetime объект для asyncpg
            params.append(datetime.strptime(f"{date_to} 23:59:59", "%Y-%m-%d %H:%M:%S"))
            param_idx += 1
        
        # Фильтр по статусу (активные/завершенные)
        status_conditions = []
        if include_active:
            status_conditions.append("finished_at IS NULL")
        if include_finished:
            status_conditions.append("finished_at IS NOT NULL")
        
        if status_conditions:
            query += f" AND ({' OR '.join(status_conditions)})"
        
        query += " ORDER BY user_id, provider_type, created_at ASC"
        
        print(f"📊 Выполнение запроса к БД...")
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
        
        print(f"✅ Получено {len(conversations)} сообщений")
        return conversations
    
    def group_conversations(self, conversations: List[Dict[str, Any]]) -> Dict[int, Dict[str, List[Dict[str, Any]]]]:
        """
        Группирует диалоги по пользователям и провайдерам.
        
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
        """Экспортирует диалог в JSON формат"""
        filename = self.output_dir / f"user_{user_id}_{provider}.json"
        
        export_data = {
            'user_id': user_id,
            'provider_type': provider,
            'total_messages': len(messages),
            'export_timestamp': datetime.now(timezone.utc).isoformat(),
            'conversations': []
        }
        
        # Группируем по сессиям (по finished_at)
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
            
            # Если сообщение завершено, начинаем новую сессию
            if msg['finished_at'] is not None:
                sessions.append({
                    'session_start': format_datetime(current_session[0]['created_at']) if current_session else None,
                    'session_end': format_datetime(msg['finished_at']),
                    'messages': current_session.copy()
                })
                current_session = []
        
        # Добавляем незавершенную сессию, если есть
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
        """Экспортирует диалог в текстовый формат"""
        filename = self.output_dir / f"user_{user_id}_{provider}.txt"
        
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(f"=" * 80 + "\n")
            f.write(f"ИСТОРИЯ ДИАЛОГОВ\n")
            f.write(f"=" * 80 + "\n\n")
            f.write(f"Пользователь ID: {user_id}\n")
            f.write(f"Провайдер: {provider}\n")
            f.write(f"Всего сообщений: {len(messages)}\n")
            f.write(f"Дата экспорта: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}\n")
            f.write(f"\n" + "=" * 80 + "\n\n")
            
            current_session_num = 1
            last_finished_at = None
            
            for i, msg in enumerate(messages, 1):
                # Начало новой сессии
                if last_finished_at is not None and msg['finished_at'] != last_finished_at:
                    current_session_num += 1
                    f.write(f"\n{'─' * 80}\n")
                    f.write(f"СЕССИЯ #{current_session_num}\n")
                    f.write(f"{'─' * 80}\n\n")
                
                # Если это первое сообщение
                if i == 1:
                    f.write(f"СЕССИЯ #{current_session_num}\n")
                    f.write(f"{'─' * 80}\n\n")
                
                # Форматируем роль
                role_display = {
                    'user': '👤 ПОЛЬЗОВАТЕЛЬ',
                    'assistant': '🤖 АССИСТЕНТ',
                    'system': '⚙️ СИСТЕМА'
                }.get(msg['role'], msg['role'].upper())
                
                f.write(f"[{format_datetime(msg['created_at'])}] {role_display}:\n")
                f.write(f"{msg['content']}\n")
                
                # Метаданные, если есть
                if msg['metadata']:
                    f.write(f"\n  📎 Метаданные: {json.dumps(msg['metadata'], ensure_ascii=False)}\n")
                
                f.write(f"\n")
                
                last_finished_at = msg['finished_at']
            
            # Статус последней сессии
            if messages:
                last_msg = messages[-1]
                if last_msg['finished_at']:
                    f.write(f"\n✅ Сессия завершена: {format_datetime(last_msg['finished_at'])}\n")
                else:
                    f.write(f"\n⏳ Сессия активна\n")
        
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
        """Экспортирует все диалоги с заданными фильтрами"""
        print(f"\n🚀 Начало экспорта диалогов")
        print(f"📁 Директория вывода: {self.output_dir.absolute()}")
        print(f"📋 Формат: {output_format}")
        
        if user_id:
            print(f"👤 Фильтр по пользователю: {user_id}")
        if provider_type:
            print(f"🔧 Фильтр по провайдеру: {provider_type}")
        if date_from:
            print(f"📅 С даты: {date_from}")
        if date_to:
            print(f"📅 По дату: {date_to}")
        
        print()
        
        # Получаем диалоги
        conversations = await self.get_conversations(
            user_id=user_id,
            provider_type=provider_type,
            date_from=date_from,
            date_to=date_to,
            include_active=include_active,
            include_finished=include_finished,
        )
        
        if not conversations:
            print("⚠️ Диалоги не найдены")
            return
        
        # Группируем по пользователям и провайдерам
        grouped = self.group_conversations(conversations)
        
        print(f"\n📊 Найдено пользователей: {len(grouped)}")
        
        # Экспортируем
        total_files = 0
        for uid, providers in grouped.items():
            for provider, messages in providers.items():
                print(f"\n👤 User {uid} | {provider} ({len(messages)} сообщений)")
                
                if output_format in ['json', 'both']:
                    self.export_to_json(uid, provider, messages)
                    total_files += 1
                
                if output_format in ['txt', 'both']:
                    self.export_to_text(uid, provider, messages)
                    total_files += 1
        
        print(f"\n✅ Экспорт завершен! Создано файлов: {total_files}")
        print(f"📁 Файлы сохранены в: {self.output_dir.absolute()}")


async def main():
    parser = argparse.ArgumentParser(
        description="Экспорт истории диалогов пользователей из БД",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    
    parser.add_argument('--user-id', type=int, help='Экспортировать только для конкретного пользователя')
    parser.add_argument('--provider', type=str, help='Фильтр по типу провайдера')
    parser.add_argument('--output-dir', type=str, default='./exports/conversations', help='Директория для сохранения')
    parser.add_argument('--format', type=str, choices=['json', 'txt', 'both'], default='both', help='Формат вывода')
    parser.add_argument('--date-from', type=str, help='Начальная дата (YYYY-MM-DD)')
    parser.add_argument('--date-to', type=str, help='Конечная дата (YYYY-MM-DD)')
    parser.add_argument('--include-active', action='store_true', help='Включить активные (незавершенные) сессии')
    parser.add_argument('--no-finished', action='store_true', help='Исключить завершенные сессии')
    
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
