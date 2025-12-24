"""
Тесты для PostgreSQL FSM Storage.

Тестируемый модуль:
- app/storage/postgres_fsm_storage.py

Тестируемые компоненты:
- PostgresFSMStorage класс
- _normalize_db_url функция
- Методы: __init__, _get_pool, _make_key, set_state, get_state, set_data, get_data, close
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from aiogram.fsm.storage.base import StorageKey

from app.storage.postgres_fsm_storage import (
    PostgresFSMStorage,
    _normalize_db_url,
)


def create_storage_key(bot_id: int = 123, chat_id: int = 456, user_id: int = 789) -> StorageKey:
    """Создает StorageKey для тестов"""
    return StorageKey(
        bot_id=bot_id,
        chat_id=chat_id,
        user_id=user_id,
    )


def create_mock_pool_with_connection(mock_conn):
    """
    Создаёт mock pool с корректным context manager для async with pool.acquire().
    
    Args:
        mock_conn: Mock объект соединения
        
    Returns:
        Mock pool
    """
    mock_pool = AsyncMock()
    # Настраиваем pool.acquire() как асинхронный контекстный менеджер
    mock_acquire_cm = AsyncMock()
    mock_acquire_cm.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_acquire_cm.__aexit__ = AsyncMock(return_value=None)
    mock_pool.acquire = MagicMock(return_value=mock_acquire_cm)
    return mock_pool


class TestNormalizeDbUrl:
    """Тесты для функции _normalize_db_url"""

    def test_normalize_db_url_with_asyncpg(self):
        """Тест: конвертация sqlalchemy-style URL в asyncpg URL"""
        url = "postgresql+asyncpg://user:pass@host:5432/db"
        result = _normalize_db_url(url)
        assert result == "postgresql://user:pass@host:5432/db"

    def test_normalize_db_url_without_asyncpg(self):
        """Тест: URL без +asyncpg остается без изменений"""
        url = "postgresql://user:pass@host:5432/db"
        result = _normalize_db_url(url)
        assert result == url

    def test_normalize_db_url_none(self):
        """Тест: None возвращается как есть"""
        result = _normalize_db_url(None)
        assert result is None

    def test_normalize_db_url_empty_string(self):
        """Тест: пустая строка возвращается как есть"""
        result = _normalize_db_url("")
        assert result == ""


class TestPostgresFSMStorageInit:
    """Тесты для __init__ метода"""

    def test_init_with_url(self):
        """Тест: инициализация с явным URL"""
        storage = PostgresFSMStorage("postgresql://user:pass@host:5432/db")
        assert storage.database_url == "postgresql://user:pass@host:5432/db"
        assert storage._pool is None
        assert storage._pool_lock is not None

    def test_init_with_none(self):
        """Тест: инициализация без URL (берется из Settings)"""
        with patch("app.storage.postgres_fsm_storage.Settings") as mock_settings:
            mock_settings.return_value.DATABASE_URL = "postgresql://localhost/test"
            storage = PostgresFSMStorage()
            assert storage.database_url == "postgresql://localhost/test"
            assert storage._pool is None
            assert storage._pool_lock is not None

    def test_init_normalizes_url(self):
        """Тест: URL нормализуется при инициализации"""
        storage = PostgresFSMStorage("postgresql+asyncpg://user:pass@host:5432/db")
        assert storage.database_url == "postgresql://user:pass@host:5432/db"
        assert storage._pool is None
        assert storage._pool_lock is not None


class TestPostgresFSMStorageGetPool:
    """Тесты для метода _get_pool"""

    @pytest.mark.asyncio
    async def test_get_pool_success(self):
        """Тест: успешное создание connection pool"""
        storage = PostgresFSMStorage("postgresql://user:pass@host:5432/db")
        
        with patch("asyncpg.create_pool", new_callable=AsyncMock) as mock_create_pool:
            mock_pool = AsyncMock()
            mock_create_pool.return_value = mock_pool
            
            result = await storage._get_pool()
            
            assert result == mock_pool
            assert storage._pool == mock_pool
            mock_create_pool.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_pool_reuse_existing(self):
        """Тест: переиспользование существующего pool"""
        storage = PostgresFSMStorage("postgresql://user:pass@host:5432/db")
        
        with patch("asyncpg.create_pool", new_callable=AsyncMock) as mock_create_pool:
            mock_pool = AsyncMock()
            mock_create_pool.return_value = mock_pool
            
            # Первый вызов создаёт pool
            result1 = await storage._get_pool()
            # Второй вызов возвращает тот же pool
            result2 = await storage._get_pool()
            
            assert result1 == result2 == mock_pool
            # create_pool должен быть вызван только один раз
            mock_create_pool.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_pool_no_database_url(self):
        """Тест: создание pool без DATABASE_URL"""
        with patch("app.storage.postgres_fsm_storage.Settings") as mock_settings:
            mock_settings.return_value.DATABASE_URL = None
            storage = PostgresFSMStorage(None)
            
            result = await storage._get_pool()
            
            assert result is None

    @pytest.mark.asyncio
    async def test_get_pool_exception(self):
        """Тест: обработка исключения при создании pool"""
        storage = PostgresFSMStorage("postgresql://user:pass@host:5432/db")
        
        with patch("asyncpg.create_pool", new_callable=AsyncMock, side_effect=Exception("Connection error")):
            result = await storage._get_pool()
            
            assert result is None


class TestPostgresFSMStorageMakeKey:
    """Тесты для метода _make_key"""

    def test_make_key_all_parts(self):
        """Тест: создание ключа со всеми частями"""
        storage = PostgresFSMStorage("postgresql://test")
        key = create_storage_key(bot_id=123, chat_id=456, user_id=789)
        
        result = storage._make_key(key)
        
        assert result == "123:456:789"

    def test_make_key_without_bot_id(self):
        """Тест: создание ключа без bot_id"""
        storage = PostgresFSMStorage("postgresql://test")
        key = create_storage_key(bot_id=None, chat_id=456, user_id=789)
        
        result = storage._make_key(key)
        
        assert result == "456:789"

    def test_make_key_only_user_id(self):
        """Тест: создание ключа только с user_id"""
        storage = PostgresFSMStorage("postgresql://test")
        key = create_storage_key(bot_id=None, chat_id=None, user_id=789)
        
        result = storage._make_key(key)
        
        assert result == "789"


class TestPostgresFSMStorageSetState:
    """Тесты для метода set_state"""

    @pytest.mark.asyncio
    async def test_set_state_success(self):
        """Тест: успешное сохранение состояния"""
        storage = PostgresFSMStorage("postgresql://test")
        key = create_storage_key()
        state = MagicMock()
        state.state = "TestState"
        
        with patch("asyncpg.create_pool", new_callable=AsyncMock) as mock_create_pool:
            mock_conn = AsyncMock()
            mock_conn.execute = AsyncMock()
            mock_pool = create_mock_pool_with_connection(mock_conn)
            mock_create_pool.return_value = mock_pool
            
            await storage.set_state(key, state)
            
            mock_conn.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_set_state_clear(self):
        """Тест: очистка состояния (state=None)"""
        storage = PostgresFSMStorage("postgresql://test")
        key = create_storage_key()
        
        with patch("asyncpg.create_pool", new_callable=AsyncMock) as mock_create_pool:
            mock_conn = AsyncMock()
            mock_conn.execute = AsyncMock()
            mock_pool = create_mock_pool_with_connection(mock_conn)
            mock_create_pool.return_value = mock_pool
            
            await storage.set_state(key, None)
            
            mock_conn.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_set_state_no_connection(self):
        """Тест: сохранение состояния без подключения"""
        storage = PostgresFSMStorage(None)
        key = create_storage_key()
        state = MagicMock()
        state.state = "TestState"
        
        await storage.set_state(key, state)
        
        # Не должно быть исключений

    @pytest.mark.asyncio
    async def test_set_state_exception(self):
        """Тест: обработка исключения при сохранении"""
        storage = PostgresFSMStorage("postgresql://test")
        key = create_storage_key()
        state = MagicMock()
        state.state = "TestState"
        
        with patch("asyncpg.create_pool", new_callable=AsyncMock) as mock_create_pool:
            mock_conn = AsyncMock()
            mock_conn.execute = AsyncMock(side_effect=Exception("DB error"))
            mock_pool = create_mock_pool_with_connection(mock_conn)
            mock_create_pool.return_value = mock_pool
            
            # Исключение должно быть обработано (не падаем)
            await storage.set_state(key, state)


class TestPostgresFSMStorageGetState:
    """Тесты для метода get_state"""

    @pytest.mark.asyncio
    async def test_get_state_success(self):
        """Тест: успешное получение состояния"""
        storage = PostgresFSMStorage("postgresql://test")
        key = create_storage_key()
        
        with patch("asyncpg.create_pool", new_callable=AsyncMock) as mock_create_pool:
            mock_conn = AsyncMock()
            mock_row = MagicMock()
            mock_row.__getitem__ = MagicMock(return_value="TestState")
            mock_conn.fetchrow = AsyncMock(return_value=mock_row)
            mock_pool = create_mock_pool_with_connection(mock_conn)
            mock_create_pool.return_value = mock_pool
            
            result = await storage.get_state(key)
            
            assert result == "TestState"

    @pytest.mark.asyncio
    async def test_get_state_not_found(self):
        """Тест: состояние не найдено"""
        storage = PostgresFSMStorage("postgresql://test")
        key = create_storage_key()
        
        with patch("asyncpg.create_pool", new_callable=AsyncMock) as mock_create_pool:
            mock_conn = AsyncMock()
            mock_conn.fetchrow = AsyncMock(return_value=None)
            mock_pool = create_mock_pool_with_connection(mock_conn)
            mock_create_pool.return_value = mock_pool
            
            result = await storage.get_state(key)
            
            assert result is None

    @pytest.mark.asyncio
    async def test_get_state_no_connection(self):
        """Тест: получение состояния без подключения"""
        with patch("app.storage.postgres_fsm_storage.Settings") as mock_settings:
            mock_settings.return_value.DATABASE_URL = None
            storage = PostgresFSMStorage(None)
            key = create_storage_key()
            
            result = await storage.get_state(key)
            
            assert result is None

    @pytest.mark.asyncio
    async def test_get_state_exception(self):
        """Тест: обработка исключения при получении"""
        storage = PostgresFSMStorage("postgresql://test")
        key = create_storage_key()
        
        with patch("asyncpg.create_pool", new_callable=AsyncMock) as mock_create_pool:
            mock_conn = AsyncMock()
            mock_conn.fetchrow = AsyncMock(side_effect=Exception("DB error"))
            mock_pool = create_mock_pool_with_connection(mock_conn)
            mock_create_pool.return_value = mock_pool
            
            result = await storage.get_state(key)
            
            assert result is None


class TestPostgresFSMStorageSetData:
    """Тесты для метода set_data"""

    @pytest.mark.asyncio
    async def test_set_data_success(self):
        """Тест: успешное сохранение данных"""
        storage = PostgresFSMStorage("postgresql://test")
        key = create_storage_key()
        data = {"turn_count": 5, "test": "value"}
        
        with patch("asyncpg.create_pool", new_callable=AsyncMock) as mock_create_pool:
            mock_conn = AsyncMock()
            mock_conn.execute = AsyncMock()
            mock_pool = create_mock_pool_with_connection(mock_conn)
            mock_create_pool.return_value = mock_pool
            
            await storage.set_data(key, data)
            
            mock_conn.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_set_data_with_set(self):
        """Тест: сохранение данных со set (конвертация в list)"""
        storage = PostgresFSMStorage("postgresql://test")
        key = create_storage_key()
        data = {"total_provd_achieved": {"Behavior", "Result"}}
        
        with patch("asyncpg.create_pool", new_callable=AsyncMock) as mock_create_pool, \
             patch("json.dumps") as mock_dumps:
            mock_conn = AsyncMock()
            mock_conn.execute = AsyncMock()
            mock_pool = create_mock_pool_with_connection(mock_conn)
            mock_create_pool.return_value = mock_pool
            
            await storage.set_data(key, data)
            
            # Проверяем, что set был конвертирован в list
            call_args = mock_dumps.call_args[0][0]
            assert isinstance(call_args["total_provd_achieved"], list)

    @pytest.mark.asyncio
    async def test_set_data_no_connection(self):
        """Тест: сохранение данных без подключения"""
        storage = PostgresFSMStorage(None)
        key = create_storage_key()
        data = {"test": "value"}
        
        await storage.set_data(key, data)
        
        # Не должно быть исключений

    @pytest.mark.asyncio
    async def test_set_data_exception(self):
        """Тест: обработка исключения при сохранении"""
        storage = PostgresFSMStorage("postgresql://test")
        key = create_storage_key()
        data = {"test": "value"}
        
        with patch("asyncpg.create_pool", new_callable=AsyncMock) as mock_create_pool:
            mock_conn = AsyncMock()
            mock_conn.execute = AsyncMock(side_effect=Exception("DB error"))
            mock_pool = create_mock_pool_with_connection(mock_conn)
            mock_create_pool.return_value = mock_pool
            
            # Исключение должно быть обработано (не падаем)
            await storage.set_data(key, data)


class TestPostgresFSMStorageGetData:
    """Тесты для метода get_data"""

    @pytest.mark.asyncio
    async def test_get_data_success(self):
        """Тест: успешное получение данных"""
        storage = PostgresFSMStorage("postgresql://test")
        key = create_storage_key()
        
        with patch("asyncpg.create_pool", new_callable=AsyncMock) as mock_create_pool, \
             patch("json.loads") as mock_loads:
            mock_conn = AsyncMock()
            mock_row = MagicMock()
            mock_row.__getitem__ = MagicMock(return_value='{"test": "value"}')
            mock_conn.fetchrow = AsyncMock(return_value=mock_row)
            mock_pool = create_mock_pool_with_connection(mock_conn)
            mock_create_pool.return_value = mock_pool
            mock_loads.return_value = {"test": "value"}
            
            result = await storage.get_data(key)
            
            assert result == {"test": "value"}

    @pytest.mark.asyncio
    async def test_get_data_not_found(self):
        """Тест: данные не найдены"""
        storage = PostgresFSMStorage("postgresql://test")
        key = create_storage_key()
        
        with patch("asyncpg.create_pool", new_callable=AsyncMock) as mock_create_pool:
            mock_conn = AsyncMock()
            mock_conn.fetchrow = AsyncMock(return_value=None)
            mock_pool = create_mock_pool_with_connection(mock_conn)
            mock_create_pool.return_value = mock_pool
            
            result = await storage.get_data(key)
            
            assert result == {}

    @pytest.mark.asyncio
    async def test_get_data_with_provd_list(self):
        """Тест: восстановление set из list для total_provd_achieved"""
        storage = PostgresFSMStorage("postgresql://test")
        key = create_storage_key()
        
        with patch("asyncpg.create_pool", new_callable=AsyncMock) as mock_create_pool, \
             patch("json.loads") as mock_loads:
            mock_conn = AsyncMock()
            mock_row = MagicMock()
            mock_row.__getitem__ = MagicMock(return_value='{"total_provd_achieved": ["Behavior"]}')
            mock_conn.fetchrow = AsyncMock(return_value=mock_row)
            mock_pool = create_mock_pool_with_connection(mock_conn)
            mock_create_pool.return_value = mock_pool
            mock_loads.return_value = {"total_provd_achieved": ["Behavior"]}
            
            result = await storage.get_data(key)
            
            assert isinstance(result["total_provd_achieved"], set)
            assert "Behavior" in result["total_provd_achieved"]

    @pytest.mark.asyncio
    async def test_get_data_no_connection(self):
        """Тест: получение данных без подключения"""
        with patch("app.storage.postgres_fsm_storage.Settings") as mock_settings:
            mock_settings.return_value.DATABASE_URL = None
            storage = PostgresFSMStorage(None)
            key = create_storage_key()
            
            result = await storage.get_data(key)
            
            assert result == {}

    @pytest.mark.asyncio
    async def test_get_data_exception(self):
        """Тест: обработка исключения при получении"""
        storage = PostgresFSMStorage("postgresql://test")
        key = create_storage_key()
        
        with patch("asyncpg.create_pool", new_callable=AsyncMock) as mock_create_pool:
            mock_conn = AsyncMock()
            mock_conn.fetchrow = AsyncMock(side_effect=Exception("DB error"))
            mock_pool = create_mock_pool_with_connection(mock_conn)
            mock_create_pool.return_value = mock_pool
            
            result = await storage.get_data(key)
            
            assert result == {}


class TestPostgresFSMStorageClose:
    """Тесты для метода close"""

    @pytest.mark.asyncio
    async def test_close_with_pool(self):
        """Тест: закрытие pool при наличии соединения"""
        storage = PostgresFSMStorage("postgresql://test")
        
        # Создаём mock pool
        mock_pool = AsyncMock()
        mock_pool.close = AsyncMock()
        storage._pool = mock_pool
        
        await storage.close()
        
        # Pool должен быть закрыт
        mock_pool.close.assert_called_once()
        assert storage._pool is None

    @pytest.mark.asyncio
    async def test_close_without_pool(self):
        """Тест: закрытие без активного pool"""
        storage = PostgresFSMStorage("postgresql://test")
        
        # Pool не создан
        assert storage._pool is None
        
        # Не должно быть исключений
        await storage.close()
        
        assert storage._pool is None

