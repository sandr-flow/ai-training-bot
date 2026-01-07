"""Bot entry point supporting polling and webhook.

What it does:
- Loads config from .env (pydantic-settings).
- Configures logging.
- Starts Prometheus metrics on a separate port.
- Initializes APScheduler (jobs/newsletters to be added later).
- Creates Bot/Dispatcher/Router (aiogram v3) and handles /start.
- Starts polling (dev) or webhook (production).
- Graceful shutdown for zero-downtime deploys.
"""

import asyncio
import logging
import signal
from contextlib import asynccontextmanager
from typing import Optional

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.metrics import start_metrics
from app.config.settings import Settings
from app.storage import PostgresFSMStorage
from app.handlers.auth import router as auth_router
from app.cases.fb_employee.handler import router as case_fb_employee_router
from app.cases.fb_peer.handler import router as case_fb_peer_router
from app.cases.career_dialog.handler import router as case_career_dialog_router
from app.handlers.nav import router as nav_router
from app.handlers.rating import router as rating_router
from app.handlers.help import router as help_router
from app.handlers.fallback import router as fallback_router
from app.services.auth import run_migrations
from app.db import db, normalize_db_url
from app.services.ai_service import initialize_ai_providers
from app.middlewares.errors import ErrorsMiddleware
from app.middlewares.roles import RolesMiddleware

# Import exporter (use its _export_once and config)
# Temporarily disabled to avoid Google OAuth connection issues
# try:
#     from standalone.db_to_sheets import ExportSettings, _export_once as export_once
# except Exception:
#     ExportSettings = None  # type: ignore
#     export_once = None  # type: ignore
ExportSettings = None  # type: ignore
export_once = None  # type: ignore

# -----------------------------
# App configuration loaded from app/config/settings.py
# -----------------------------


# -----------------------------
# Prometheus metrics imported from app/metrics.py
# -----------------------------


# -----------------------------
# Routers: all handlers moved to app/handlers/auth.py etc.
# -----------------------------


# -----------------------------
# Global variables for graceful shutdown
# -----------------------------
shutdown_event = asyncio.Event()


# -----------------------------
# Health check endpoint
# -----------------------------
async def health_check(request: web.Request) -> web.Response:
    """Health check for Amvera."""
    return web.Response(text="OK", status=200)


# -----------------------------
# Application initialization and startup
# -----------------------------
async def main() -> None:
    settings = Settings()

    # 1) Logging (simple and clear; can switch to JSON later)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    logger = logging.getLogger("bot")

    # 2) Sentry (if DSN provided)
    if settings.SENTRY_DSN:
        try:
            import sentry_sdk

            sentry_sdk.init(
                dsn=settings.SENTRY_DSN,
                environment=settings.SENTRY_ENV,
                # Tracing can be enabled later; kept off for 80/20
                traces_sample_rate=0.0,
            )
            logger.info("Sentry initialized")
        except Exception as e:
            logger.warning("Failed to initialize Sentry: %s", e)

    # Database migrations (if DATABASE_URL is set)
    if settings.DATABASE_URL:
        logger.info("📊 DB Configuration:")
        logger.info("  DATABASE_URL: %s", settings.DATABASE_URL.split('@')[1] if '@' in settings.DATABASE_URL else settings.DATABASE_URL)
        run_migrations(logger, normalize_db_url(settings.DATABASE_URL))
        
        # Initialize centralized connection pool
        if await db.connect(settings.DATABASE_URL):
            logger.info("✅ Centralized database pool connected")
        else:
            logger.error("❌ Failed to connect to DB")
    else:
        logger.warning("⚠️  DATABASE_URL not set → using in-memory storage (data lost on restart)")
    
    # Initialize AI providers
    initialize_ai_providers()
    
    # Select FSM storage: PostgreSQL if DATABASE_URL present, else Memory
    if settings.DATABASE_URL and db.is_connected:
        fsm_storage = PostgresFSMStorage()
        logger.info("✅ PostgresFSMStorage: FSM states saved to DB")
    else:
        fsm_storage = MemoryStorage()
        logger.info("⚠️  MemoryStorage: FSM states in memory (lost on restart)")

    # 3) Prometheus metrics (start light HTTP server on separate port)
    try:
        start_metrics(settings.METRICS_PORT)
        logger.info("Prometheus metrics available at http://localhost:%d/", settings.METRICS_PORT)
    except Exception as e:
        logger.warning("Failed to start metrics server: %s", e)

    # 4) Task scheduler (newsletters and periodic jobs)
    scheduler = AsyncIOScheduler(timezone=settings.APSCHEDULER_TIMEZONE)
    # Background export to Google Sheets (temporarily disabled)
    # if settings.SHEETS_EXPORT_ENABLED and ExportSettings and export_once:
    #     try:
    #         export_settings = ExportSettings()
    #         interval = max(30, int(export_settings.EXPORT_INTERVAL_SECONDS))
    #         async def export_job():
    #             try:
    #                 await export_once(export_settings)
    #             except Exception as e:
    #                 logger = logging.getLogger("sheets_export")
    #                 logger.warning(f"Background export error: {e}")
    #         # First run immediately after start
    #         asyncio.create_task(export_job())
    #         # Periodic run via APScheduler
    #         scheduler.add_job(export_job, "interval", seconds=interval, id="sheets_export")
    #     except Exception as e:
    #         logger = logging.getLogger("sheets_export")
    #         logger.warning(f"Google Sheets exporter not initialized: {e}")
    scheduler.start()
    logger.info("APScheduler started")

    # 5) aiogram initialization (Bot, Dispatcher, Routers)
    bot = Bot(token=settings.BOT_TOKEN)
    dp = Dispatcher(storage=fsm_storage)
    # Global middlewares: errors and roles context
    dp.update.outer_middleware(ErrorsMiddleware())
    dp.update.outer_middleware(RolesMiddleware())
    # Ensure per-pipeline coverage
    dp.message.outer_middleware(ErrorsMiddleware())
    dp.message.outer_middleware(RolesMiddleware())
    dp.callback_query.outer_middleware(ErrorsMiddleware())
    dp.callback_query.outer_middleware(RolesMiddleware())

    # Connect routers
    dp.include_router(auth_router)
    dp.include_router(help_router)
    dp.include_router(case_fb_employee_router)
    dp.include_router(case_fb_peer_router)
    dp.include_router(case_career_dialog_router)
    dp.include_router(nav_router)
    dp.include_router(rating_router)
    # Must be last: catch-all handlers
    dp.include_router(fallback_router)

    # Signal handler for graceful shutdown
    def handle_signal(signum, frame):
        logger.info(f"Received signal {signum}, starting graceful shutdown...")
        shutdown_event.set()

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    try:
        if settings.WEBHOOK_ENABLED and settings.WEBHOOK_HOST:
            # WEBHOOK MODE (Production)
            logger.info("Starting in webhook mode")
            
            # Set webhook
            webhook_url = f"{settings.WEBHOOK_HOST.rstrip('/')}{settings.WEBHOOK_PATH}"
            await bot.set_webhook(
                url=webhook_url,
                allowed_updates=dp.resolve_used_update_types(),
                drop_pending_updates=False,  # Don't lose messages on deploy
            )
            logger.info(f"Webhook set: {webhook_url}")

            # Create aiohttp app
            app = web.Application()
            
            # Add health check endpoint
            app.router.add_get("/health", health_check)
            app.router.add_get("/", health_check)  # For availability check
            
            # Configure webhook handler
            webhook_handler = SimpleRequestHandler(
                dispatcher=dp,
                bot=bot,
            )
            webhook_handler.register(app, path=settings.WEBHOOK_PATH)
            
            # Start server
            runner = web.AppRunner(app)
            await runner.setup()
            site = web.TCPSite(runner, "0.0.0.0", settings.WEBHOOK_PORT)
            await site.start()
            
            logger.info(f"Webhook server started on port {settings.WEBHOOK_PORT}")
            logger.info(f"Health check available at http://0.0.0.0:{settings.WEBHOOK_PORT}/health")
            
            # Wait for stop signal
            await shutdown_event.wait()
            
            logger.info("Starting graceful shutdown...")
            await runner.cleanup()
            await bot.delete_webhook(drop_pending_updates=False)
            
        else:
            # POLLING MODE (Development)
            logger.info("Starting in polling mode (dev)")
            
            # Delete webhook if set
            await bot.delete_webhook(drop_pending_updates=False)
            
            # Start polling with graceful shutdown
            polling_task = asyncio.create_task(
                dp.start_polling(
                    bot,
                    allowed_updates=dp.resolve_used_update_types(),
                )
            )
            
            # Wait for stop signal
            shutdown_task = asyncio.create_task(shutdown_event.wait())
            done, pending = await asyncio.wait(
                [polling_task, shutdown_task],
                return_when=asyncio.FIRST_COMPLETED
            )
            
            # Cancel remaining tasks
            for task in pending:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                    
            logger.info("Polling stopped")
            
    finally:
        # Proper cleanup on stop
        logger.info("Shutting down components...")
        scheduler.shutdown(wait=False)
        try:
            await dp.storage.close()
        except Exception as e:
            logger.warning(f"Error closing storage: {e}")
        try:
            await bot.session.close()
        except Exception as e:
            logger.warning(f"Error closing bot session: {e}")
        # Close centralized database pool
        try:
            await db.disconnect()
        except Exception as e:
            logger.warning(f"Error closing database pool: {e}")
        logger.info("Bot stopped")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        # Normal exit via Ctrl+C / OS signals
        pass