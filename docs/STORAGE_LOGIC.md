# Dialogue Storage and FSM State Logic

## Architecture

The bot uses two types of storage:

1. **ConversationStorage** — for AI dialogue history
2. **FSM Storage** — for aiogram states (FSM states, user data)

Both storages support PostgreSQL (production) and in-memory fallback (dev/tests).

### Table: `conversations`

```sql
CREATE TABLE conversations (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    provider_type VARCHAR(50) NOT NULL,  -- 'openai', 'gemini'
    role VARCHAR(50) NOT NULL,           -- 'system', 'user', 'assistant'
    content TEXT NOT NULL,
    metadata JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ              -- NULL = active session
);

CREATE INDEX idx_conversations_user_provider 
ON conversations (user_id, provider_type, finished_at, created_at);
```

### Table: `fsm_storage`

```sql
CREATE TABLE fsm_storage (
    storage_key VARCHAR(255) PRIMARY KEY,  -- "bot_id:chat_id:user_id"
    bot_id BIGINT,
    chat_id BIGINT,
    user_id BIGINT,
    state VARCHAR(255),                    -- FSM state (e.g., "AIChat:waiting_user")
    data JSONB NOT NULL DEFAULT '{}',      -- User data (turn_count, dialogue_entries, etc.)
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_fsm_storage_user 
ON fsm_storage (user_id, updated_at);
```

**Data stored in `data` field:**
- `turn_count` — dialogue turn count
- `dialogue_entries` — dialogue history for analysis
- `total_provd_achieved` — achieved PROVD components
- Other state data from `FSMContext`

## Session Lifecycle

### 1. Active Session
- `finished_at IS NULL` — session is active
- All messages with `finished_at IS NULL` are loaded at dialogue start
- On bot restart, history is restored from database

### 2. Session Termination
Session is marked as finished (`finished_at = NOW()`) in these cases:

#### a) Starting a new case
- Commands: `/career`, `/fbpeer`, `/fbemployee`
- Button: "Start dialogue"
- Function: `clear_case_conversations(case_id, user_id)`

#### b) Restarting current case
- Button: "Start over" (restart)
- Function: `clear_case_conversations(case_id, user_id)`

#### c) Return to main menu
- Command: `/start`
- Button: "Main menu" (from dialogue)
- Button: "Main menu" (from navigation)
- Function: `clear_all_conversations(user_id)` — clears ALL providers

#### d) After receiving analysis
- Reviewer session is cleared immediately after analysis generation
- User's main session remains active (user can continue)

## Cleanup Functions

### `clear_case_conversations(case_id: str, user_id: int)`
Clears history for all providers associated with a specific case:
- dialogue.primary / dialogue.fallback
- reviewer.primary / reviewer.fallback

### `clear_all_conversations(user_id: int)`
Clears history for ALL available providers (OpenAI, Gemini, etc.).
Used on full dialogue exit (return to main menu, `/start`).

## Recovery After Restart

### Dialogue History (ConversationStorage)

1. Bot restarts (deploy, restart)
2. User sends a message
3. Provider loads history from database:
   ```sql
   SELECT role, content, metadata
   FROM conversations
   WHERE user_id = $1 AND provider_type = $2 AND finished_at IS NULL
   ORDER BY created_at ASC
   ```
4. Dialogue continues from the same point

### FSM States (PostgresFSMStorage)

1. Bot restarts
2. User sends a message
3. aiogram automatically loads state from database:
   ```sql
   SELECT state, data
   FROM fsm_storage
   WHERE storage_key = $1
   ```
4. FSM state and data (`turn_count`, `dialogue_entries`, etc.) are restored
5. User can continue dialogue from the same point

**Important:** Both storages work independently:
- `conversations` — for AI context (message history)
- `fsm_storage` — for bot state (FSM state, counters, temporary data)

## Configuration

### PostgreSQL (production)
```python
# .env
DATABASE_URL=postgresql://user:pass@host:5432/dbname

# Automatically uses:
# - PostgresStorage for dialogue history
# - PostgresFSMStorage for FSM states
```

### In-Memory (dev/tests)
```python
# .env without DATABASE_URL

# Automatically uses:
# - InMemoryStorage for dialogue history
# - MemoryStorage for FSM states
# ⚠️ Everything is lost on restart
```

### Production Mode (webhook)

With webhook, states are saved to PostgreSQL:
- Bot can restart without losing active dialogues
- Users can continue dialogue after deploy
- Graceful shutdown saves all states before stopping

### Local Mode (polling)

With polling:
- With `DATABASE_URL`: states saved to PostgreSQL
- Without `DATABASE_URL`: states in memory (lost on Ctrl+C)

## Retention Policy

Old finished sessions can be deleted via cron:
```sql
-- Delete old dialogues
DELETE FROM conversations
WHERE finished_at < NOW() - INTERVAL '30 days';

-- Delete old FSM states (inactive for more than 7 days)
DELETE FROM fsm_storage
WHERE updated_at < NOW() - INTERVAL '7 days';
```

## Migration

Both tables are created automatically on bot startup via Alembic:
1. On bot start, `run_migrations()` from `app/services/auth.py` is called
2. Alembic executes `alembic upgrade head`
3. Migration `b66012ceafd1_initial_schema.py` creates `conversations` and `fsm_storage` tables

**Requirements:** ensure the following are installed:
```bash
pip install alembic sqlalchemy
# or
pip install -r requirements.txt
```

## Testing Session Recovery

### Scenario 1: Bot restart during dialogue

1. Start bot with `DATABASE_URL`
2. Begin dialogue (e.g., `/fbpeer` → "Start dialogue")
3. Send several messages
4. Stop bot (Ctrl+C)
5. Start bot again
6. Send a message — dialogue should continue

### Scenario 2: Check state in database

```sql
-- View active FSM states
SELECT user_id, state, data, updated_at
FROM fsm_storage
ORDER BY updated_at DESC;

-- View active dialogues
SELECT user_id, provider_type, COUNT(*) as msg_count
FROM conversations
WHERE finished_at IS NULL
GROUP BY user_id, provider_type;
```

### What should be restored:

✅ FSM state (e.g., `AIChat:waiting_user`)  
✅ Dialogue data (`turn_count`, `dialogue_entries`)  
✅ AI message history (dialogue context)  
✅ Achieved PROVD components (`total_provd_achieved`)  

### What is NOT restored:

❌ Temporary typing indicator messages  
❌ Inline buttons (their IDs are not saved)  
❌ Reply keyboard state
