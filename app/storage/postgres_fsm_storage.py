"""PostgreSQL-based FSM storage for aiogram.

Saves FSM states and user data to database,
allowing session recovery after bot restart.
Uses centralized connection pool from app.db.
"""

import json
import logging
from typing import Any, Dict, Optional

from aiogram.fsm.storage.base import BaseStorage, StateType, StorageKey

from app.db import db

logger = logging.getLogger(__name__)


class PostgresFSMStorage(BaseStorage):
    """PostgreSQL storage for aiogram FSM states.
    
    Saves:
    - FSM states (state)
    - User data (data)
    
    This allows restoring active dialogues after bot restart.
    Uses global connection pool from app.db.Database.
    """

    def _make_key(self, key: StorageKey) -> str:
        """Create unique key for database record.
        
        Args:
            key: StorageKey from aiogram.
            
        Returns:
            String key like "bot_id:chat_id:user_id".
        """
        parts = []
        if key.bot_id:
            parts.append(str(key.bot_id))
        if key.chat_id:
            parts.append(str(key.chat_id))
        if key.user_id:
            parts.append(str(key.user_id))
        return ":".join(parts)

    async def set_state(self, key: StorageKey, state: StateType = None) -> None:
        """Save FSM state to database.
        
        Args:
            key: Storage key.
            state: FSM state (string or None to clear).
        """
        if not db.is_connected:
            return

        try:
            storage_key = self._make_key(key)
            state_str = state.state if state else None

            await db.execute(
                """
                INSERT INTO fsm_storage (storage_key, bot_id, chat_id, user_id, state, data, updated_at)
                VALUES ($1, $2, $3, $4, $5, '{}', NOW())
                ON CONFLICT (storage_key) 
                DO UPDATE SET state = $5, updated_at = NOW()
                """,
                storage_key,
                key.bot_id,
                key.chat_id,
                key.user_id,
                state_str,
            )
            logger.debug(f"Saved FSM state: key={storage_key}, state={state_str}")
        except Exception as e:
            logger.error(f"Error saving FSM state to DB: {e}")

    async def get_state(self, key: StorageKey) -> Optional[str]:
        """Get FSM state from database.
        
        Args:
            key: Storage key.
            
        Returns:
            State string or None.
        """
        if not db.is_connected:
            return None

        try:
            storage_key = self._make_key(key)
            
            row = await db.fetchrow(
                """
                SELECT state FROM fsm_storage
                WHERE storage_key = $1
                """,
                storage_key,
            )

            if row:
                state = row["state"]
                logger.debug(f"Loaded FSM state: key={storage_key}, state={state}")
                return state
            return None

        except Exception as e:
            logger.error(f"Error loading FSM state from DB: {e}")
            return None

    async def set_data(self, key: StorageKey, data: Dict[str, Any]) -> None:
        """Save FSM data to database.
        
        Args:
            key: Storage key.
            data: Dictionary with data.
        """
        if not db.is_connected:
            return

        try:
            storage_key = self._make_key(key)
            
            # Convert set to list for JSON serialization
            serializable_data = {}
            for k, v in data.items():
                if isinstance(v, set):
                    serializable_data[k] = list(v)
                else:
                    serializable_data[k] = v
            
            data_json = json.dumps(serializable_data)

            await db.execute(
                """
                INSERT INTO fsm_storage (storage_key, bot_id, chat_id, user_id, state, data, updated_at)
                VALUES ($1, $2, $3, $4, NULL, $5, NOW())
                ON CONFLICT (storage_key) 
                DO UPDATE SET data = $5, updated_at = NOW()
                """,
                storage_key,
                key.bot_id,
                key.chat_id,
                key.user_id,
                data_json,
            )
            logger.debug(f"Saved FSM data: key={storage_key}, data_size={len(data)}")
        except Exception as e:
            logger.error(f"Error saving FSM data to DB: {e}")

    async def get_data(self, key: StorageKey) -> Dict[str, Any]:
        """Get FSM data from database.
        
        Args:
            key: Storage key.
            
        Returns:
            Dictionary with data.
        """
        if not db.is_connected:
            return {}

        try:
            storage_key = self._make_key(key)
            
            row = await db.fetchrow(
                """
                SELECT data FROM fsm_storage
                WHERE storage_key = $1
                """,
                storage_key,
            )

            if row and row["data"]:
                data = json.loads(row["data"])
                
                # Restore set from list (for total_provd_achieved etc.)
                if "total_provd_achieved" in data and isinstance(data["total_provd_achieved"], list):
                    data["total_provd_achieved"] = set(data["total_provd_achieved"])
                
                logger.debug(f"Loaded FSM data: key={storage_key}, data_size={len(data)}")
                return data
            return {}

        except Exception as e:
            logger.error(f"Error loading FSM data from DB: {e}")
            return {}

    async def close(self) -> None:
        """Close storage.
        
        Note: connection pool is managed centrally in app.db.Database,
        so nothing is closed here.
        """
        logger.debug("PostgresFSMStorage.close() called (no-op, pool managed by app.db)")
