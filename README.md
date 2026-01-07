# EMCO Assessment Bot

A modular Telegram bot built with aiogram v3 for conducting employee assessments, peer feedback sessions, and career development dialogues using AI.

## Table of Contents

- [Background](#background)
- [Features](#features)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage](#usage)
- [Deployment](#deployment)
- [Architecture](#architecture)
- [License](#license)

## Background

EMCO Assessment Bot automates employee feedback and development processes through conversational AI. It provides structured dialogue flows for:

- **Employee Feedback** — Self-assessment sessions with AI-guided review
- **Peer Feedback** — Colleague-to-colleague evaluations
- **Career Dialogue** — Professional development consultations

The bot integrates with OpenAI and Google Gemini for natural language processing and supports voice transcription.

## Features

- ✅ Three complete interaction scenarios (fb_employee, fb_peer, career_dialog)
- ✅ User rating system
- ✅ OpenAI and Google Gemini integration
- ✅ Input validation (text length, voice duration, rate limiting)
- ✅ Voice message transcription
- ✅ Google Sheets export
- ✅ Role-based access control (user, admin)
- ✅ Graceful shutdown with zero-downtime deployments
- ✅ Prometheus metrics
- ✅ Sentry error tracking (optional)
- ✅ FSM state persistence (PostgreSQL in production)

## Tech Stack

| Component | Technology |
|-----------|------------|
| Language | Python 3.10 |
| Telegram Framework | aiogram v3.x (Routers, Middlewares, FSM) |
| Database | PostgreSQL + asyncpg |
| Scheduler | APScheduler (AsyncIOScheduler) |
| Configuration | pydantic-settings |
| Metrics | prometheus-client |
| AI Providers | OpenAI, Google Gemini |
| Export | gspread + google-auth |

## Project Structure

```
.
├── bot.py                 # Entry point (polling/webhook)
├── app/
│   ├── cases/             # Interaction scenarios
│   │   ├── fb_employee/   # Employee feedback flow
│   │   ├── fb_peer/       # Peer feedback flow
│   │   └── career_dialog/ # Career dialogue flow
│   ├── config/            # Configuration (pydantic-settings)
│   ├── handlers/          # Command handlers (/start, /help, etc.)
│   ├── keyboards/         # Inline/reply keyboards
│   ├── middlewares/       # Error handling, role checks
│   ├── providers/         # AI providers (OpenAI, Gemini)
│   ├── repositories/      # Database access layer
│   ├── services/          # Business logic
│   ├── storage/           # FSM storage implementations
│   └── utils/             # Helper utilities
├── standalone/            # Utility scripts
├── tests/                 # Test suite (pytest)
├── docs/                  # Additional documentation
├── .env.example           # Environment template
└── requirements.txt       # Dependencies
```

## Installation

### Prerequisites

- Python 3.10+
- PostgreSQL (optional for development)
- Telegram Bot Token (from [@BotFather](https://t.me/BotFather))
- OpenAI and/or Gemini API keys

### Setup

**Windows PowerShell:**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Linux/macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Configuration

Copy `.env.example` to `.env` and configure:

| Variable | Required | Description |
|----------|----------|-------------|
| `BOT_TOKEN` | Yes | Telegram bot token |
| `DATABASE_URL` | No | PostgreSQL connection string |
| `AUTH_PASSWORD_USER` | Yes | Password for user role |
| `AUTH_PASSWORD_ADMIN` | Yes | Password for admin role |
| `OPENAI_API_KEY` | No | OpenAI API key |
| `GEMINI_API_KEY` | No | Google Gemini API key |
| `WEBHOOK_ENABLED` | No | Enable webhook mode (default: false) |
| `WEBHOOK_HOST` | No | Webhook host URL |
| `METRICS_PORT` | No | Prometheus metrics port (default: 8000) |
| `SENTRY_DSN` | No | Sentry error tracking DSN |

See `.env.example` for the complete list of configuration options.

## Usage

### Development (Polling Mode)

```bash
python bot.py
```

The bot runs in polling mode by default. Prometheus metrics are available at `http://localhost:8000/`.

### Production (Webhook Mode)

Set the following environment variables:
```env
WEBHOOK_ENABLED=true
WEBHOOK_HOST=https://your-domain.com
WEBHOOK_PATH=/webhook
WEBHOOK_PORT=80
```

## Deployment

### Amvera Platform

1. Create a project on Amvera and connect your GitHub repository
2. Configure environment variables in the Amvera dashboard
3. Deploy — the platform automatically detects Python from `requirements.txt`

### Zero-Downtime Updates

The bot supports graceful shutdown:
- Stops accepting new requests on SIGTERM
- Completes in-flight message processing (up to 30s)
- Properly closes all connections
- Telegram buffers messages during switchover

Downtime: < 5 seconds | Message loss: 0

### Health Check

```bash
curl https://your-app.amvera.ru/health
```

## Architecture

The project follows a clean layered architecture:

```
Handlers → Services → Repositories → Database
    ↓
Middlewares (error handling, role checks)
    ↓
AI Providers (OpenAI, Gemini via Gateway pattern)
```

**Key patterns:**
- Gateway pattern for AI provider abstraction
- Repository pattern for database access
- Middleware pattern for cross-cutting concerns
- Async/await end-to-end

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for detailed architecture documentation.

## License

Copyright © 2024-2026 Aleksandr Salnikov. All Rights Reserved.

This source code is provided for viewing and educational purposes only. See [LICENSE](LICENSE) for details.