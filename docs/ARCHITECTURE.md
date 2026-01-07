# EMCO Assessment Bot — Architecture

## Project Structure

```
app/
├── cases/                    # Interaction scenarios
│   ├── fb_employee/         # Employee feedback
│   ├── fb_peer/             # Peer feedback
│   └── career_dialog/       # Career dialogue
├── config/
│   ├── settings.py          # Configuration (pydantic-settings)
│   └── provider_config.py   # AI provider configuration
├── handlers/                # Request handlers
│   ├── auth.py             # Authentication (/start, passwords)
│   ├── help.py             # Help (/help)
│   ├── nav.py              # Navigation (main menu)
│   ├── rating.py           # Ratings
│   └── fallback.py         # Unknown command handling
├── keyboards/              # Keyboards and buttons
│   ├── menu.py             # Main menu
│   ├── callbacks.py        # Callback data packing/unpacking
│   └── ratings.py          # Rating keyboards
├── middlewares/            # Middleware layers
│   ├── errors.py           # Error handling
│   └── roles.py            # User role verification
├── metrics.py              # Prometheus metrics
├── providers/              # AI providers
│   ├── base.py             # Base interface
│   ├── gateway.py          # Provider router
│   ├── openai.py           # OpenAI integration
│   └── gemini.py           # Google Gemini integration
├── repositories/           # Database access
│   ├── authorized_users.py # User role management
│   ├── ratings.py          # Ratings
│   ├── rating_invites.py   # Rating invitations
│   └── case_stats.py       # Case statistics
├── services/               # Business logic
│   ├── auth.py            # Authentication, DB initialization
│   ├── ai_service.py      # AI provider management
│   ├── validation_service.py # Input validation
│   └── transcription_service.py # Audio transcription
├── storage/               # FSM storage
│   ├── base.py            # Base interface
│   ├── memory_storage.py  # In-memory (dev)
│   ├── postgres_fsm_storage.py # PostgreSQL (prod)
│   └── postgres_storage.py
├── texts.py              # Text messages
└── utils/                # Utilities
    ├── case_stats.py
    ├── rating_flow.py
    └── typing_indicator.py
```

## Core Components

### Bot Entry Point (`bot.py`)

1. Load configuration from `.env` (pydantic-settings)
2. Initialize logging
3. Initialize Sentry (optional)
4. Apply database migrations (`run_migrations()`)
5. Initialize AI providers
6. Select FSM storage (PostgreSQL or Memory)
7. Start Prometheus metrics server
8. Start APScheduler
9. Register middlewares
10. Connect routers
11. Start polling (dev) or webhook (prod)
12. Graceful shutdown on SIGTERM/SIGINT

### Authentication (`app/handlers/auth.py`)

- `/start` — entry point, user role check
- Password input — role determination (user/admin)
- `/whoami` — current user information
- Stored in `authorized_users` table

### Cases (Scenarios)

Each case is a self-contained module with:
- `config.py` — configuration (prompts, parameters)
- `handler.py` — router and dialogue processing logic

**fb_employee** — employee feedback:
- Structured dialogue format
- Final AI-generated review
- Result persistence

**fb_peer** — peer feedback:
- Similar structure
- Oriented for peer-to-peer feedback

**career_dialog** — career dialogue:
- Career development consultation
- Structured output with recommendations

### AI Providers

**Gateway** (`app/providers/gateway.py`):
- Unified access point to AI models
- Provider selection (OpenAI/Gemini)
- Provider caching

**OpenAI** (`app/providers/openai.py`):
- Models: gpt-5, gpt-5-mini
- Transcription: gpt-4o-transcribe
- Text-to-model communication

**Gemini** (`app/providers/gemini.py`):
- Models: gemini-2.5-flash
- Built-in audio processing
- Multimodal handling

### Repositories (Database Access)

- **authorized_users** — user roles (user/admin)
- **ratings** — user ratings and reviews
- **rating_invites** — rating invitations
- **case_stats** — case statistics

### Services (Business Logic)

**auth.py**:
- `run_migrations()` — apply Alembic migrations
- `get_role_by_user_id()` — retrieve user role

**ai_service.py**:
- `initialize_ai_providers()` — initialization at startup
- `get_ai_gateway()` — get gateway instance
- Provider configuration management

**validation_service.py**:
- Text message validation (length, line count)
- Voice message validation (size, duration)
- Per-user rate limiting
- Blacklist word checking

**transcription_service.py**:
- Audio file downloading
- Transcription via OpenAI API
- Result caching

### Middlewares

**ErrorsMiddleware**:
- Catch all unhandled exceptions
- Error logging
- Send friendly message to user
- Graceful fallback on DB errors

**RolesMiddleware**:
- Determine user role
- Add role information to context
- Fallback on DB error (role=None)

### Storage (FSM State Storage)

**MemoryStorage** (dev):
- States stored in application memory
- Lost on restart
- Suitable for local development

**PostgresFSMStorage** (prod):
- States stored in PostgreSQL
- Persisted across restarts
- Supports scaling

## Message Processing Flow

1. **Telegram** sends an update
2. **Bot** receives and passes to Dispatcher
3. **ErrorsMiddleware** wraps processing in try/except
4. **RolesMiddleware** adds role information
5. **Router** determines appropriate handler based on state and update type
6. **Handler** processes the request:
   - For cases: sends to AI model
   - For menu: sends inline keyboard
   - For commands: executes logic
7. **Service** performs business logic:
   - Input validation
   - AI request via Gateway
   - Database operations via Repositories
8. **Response** sent to user
9. **Metrics** recorded in Prometheus

## Key Design Decisions

- **Webhook for production** — no message loss during updates
- **Graceful shutdown** — proper termination on SIGTERM
- **FSM states in DB** — compatibility for horizontal scaling
- **Gateway pattern** — unified access to AI providers
- **Repository pattern** — encapsulated database access
- **Middleware pattern** — centralized error and role handling
- **Async/await end-to-end** — asynchronous at all levels

## Configuration

All parameters loaded from `.env` via `app/config/settings.py`:
- `BOT_TOKEN` — bot token (required)
- `DATABASE_URL` — PostgreSQL connection (optional)
- `AUTH_PASSWORD_USER`, `AUTH_PASSWORD_ADMIN` — role passwords
- `OPENAI_API_KEY`, `GEMINI_API_KEY` — AI provider keys
- `WEBHOOK_ENABLED`, `WEBHOOK_HOST`, `WEBHOOK_PORT` — webhook settings
- `METRICS_PORT` — Prometheus metrics port
- Validation parameters (TEXT_MAX_LENGTH, VOICE_MAX_SIZE_MB, etc.)

## Scaling

The architecture supports:
- **Horizontal scaling** — multiple instances behind a load balancer
- **PostgreSQL FSM storage** — shared state across all instances
- **Webhook** — incoming events distributed among instances
- **Scheduler** — single active instance (via DB locks)
- **Metrics** — centralized Prometheus for all instances
