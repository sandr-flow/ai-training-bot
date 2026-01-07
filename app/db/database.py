"""
Centralized PostgreSQL connection management module.
Provides a single connection pool for the entire application.
"""

import asyncio
import logging
from typing import Optional, Any, List
from contextlib import asynccontextmanager

logger = logging.getLogger(__name__)


def normalize_db_url(database_url: Optional[str]) -> Optional[str]:
    """Convert SQLAlchemy-style URL to asyncpg URL.
    
    Args:
        database_url: Database connection string in SQLAlchemy format.
    
    Returns:
        Normalized URL for asyncpg, or None if input is None.
    """
    if not database_url:
        return None
    return database_url.replace("postgresql+asyncpg://", "postgresql://")


class Database:
    """Singleton for managing PostgreSQL connection pool.
    
    Usage:
        db = Database()
        await db.connect()
        
        async with db.connection() as conn:
            await conn.fetch("SELECT ...")
        
        await db.disconnect()
    """
    
    _instance: Optional["Database"] = None
    _pool: Any = None  # asyncpg.Pool, not imported at module level
    _lock: asyncio.Lock = asyncio.Lock()
    
    def __new__(cls) -> "Database":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    @property
    def is_connected(self) -> bool:
        """Check if database connection is established."""
        return self._pool is not None
    
    async def connect(self, database_url: Optional[str] = None) -> bool:
        """Create connection pool.
        
        Args:
            database_url: Database URL. If None, taken from Settings.
            
        Returns:
            True if connection successful, False otherwise.
        """
        if self._pool is not None:
            return True
        
        async with self._lock:
            # Double-check after acquiring lock
            if self._pool is not None:
                return True
            
            if database_url is None:
                from app.config.settings import Settings
                settings = Settings()
                database_url = settings.DATABASE_URL
            
            url = normalize_db_url(database_url)
            if not url:
                logger.warning("DATABASE_URL not set, database unavailable")
                return False
            
            try:
                import asyncpg
                
                is_local = "localhost" in url or "127.0.0.1" in url
                ssl_context = None if is_local else "prefer"
                
                self._pool = await asyncpg.create_pool(
                    url,
                    min_size=2,
                    max_size=10,
                    command_timeout=30,
                    ssl=ssl_context,
                    timeout=30,
                )
                logger.info("Database connection pool created (min=2, max=10)")
                return True
            except Exception as e:
                logger.error(f"Failed to create connection pool: {e}")
                return False
    
    async def disconnect(self) -> None:
        """Close connection pool."""
        if self._pool is not None:
            await self._pool.close()
            self._pool = None
            logger.info("Database connection pool closed")
    
    @asynccontextmanager
    async def connection(self):
        """Context manager for acquiring a connection from the pool.
        
        Usage:
            async with db.connection() as conn:
                await conn.fetch("SELECT ...")
                
        Raises:
            RuntimeError: If database is not connected.
        """
        if self._pool is None:
            raise RuntimeError("Database not connected. Call connect() first.")
        
        async with self._pool.acquire() as conn:
            yield conn
    
    async def execute(self, query: str, *args) -> str:
        """Execute a query without returning data.
        
        Args:
            query: SQL query with placeholders $1, $2, ...
            *args: Query parameters.
            
        Returns:
            Execution status string (e.g., "INSERT 0 1").
        """
        async with self.connection() as conn:
            return await conn.execute(query, *args)
    
    async def fetch(self, query: str, *args) -> List[Any]:
        """Execute a query and return all rows.
        
        Args:
            query: SQL query.
            *args: Query parameters.
            
        Returns:
            List of Record objects.
        """
        async with self.connection() as conn:
            return await conn.fetch(query, *args)
    
    async def fetchrow(self, query: str, *args) -> Optional[Any]:
        """Execute a query and return a single row.
        
        Args:
            query: SQL query.
            *args: Query parameters.
            
        Returns:
            Record object or None.
        """
        async with self.connection() as conn:
            return await conn.fetchrow(query, *args)
    
    async def fetchval(self, query: str, *args, column: int = 0) -> Optional[Any]:
        """Execute a query and return a single value.
        
        Args:
            query: SQL query.
            *args: Query parameters.
            column: Column index (default 0).
            
        Returns:
            Value or None.
        """
        async with self.connection() as conn:
            return await conn.fetchval(query, *args, column=column)


# Global singleton instance
db = Database()
