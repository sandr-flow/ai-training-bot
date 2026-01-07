"""Authentication and database migration services."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

# Re-export for backward compatibility
from app.db import normalize_db_url

__all__ = ["normalize_db_url", "run_migrations"]


def run_migrations(logger: logging.Logger, database_url: Optional[str] = None) -> None:
    """Run Alembic migrations to initialize/update database schema."""
    if not database_url:
        logger.info("DATABASE_URL not set, migrations skipped")
        return

    project_root = Path(__file__).resolve().parents[2]
    alembic_ini = project_root / "alembic.ini"

    if not alembic_ini.exists():
        logger.warning("alembic.ini file not found, migrations skipped")
        return

    try:
        import importlib

        importlib.import_module("alembic")
    except ModuleNotFoundError:
        logger.error("Alembic NOT INSTALLED! Database tables will not be created. Install: pip install alembic sqlalchemy")
        return
    except Exception as e:
        logger.warning("Failed to initialize Alembic: %s", e)
        return

    env = dict(os.environ)
    env["DATABASE_URL"] = database_url
    env["ALEMBIC_CONFIG"] = str(alembic_ini)

    existing_pythonpath = env.get("PYTHONPATH", "")
    project_path = str(project_root)
    env["PYTHONPATH"] = project_path if not existing_pythonpath else f"{project_path}{os.pathsep}{existing_pythonpath}"

    command = [sys.executable, "-m", "alembic", "upgrade", "head"]

    try:
        logger.info("Applying database migrations...")
        result = subprocess.run(
            command,
            cwd=str(project_root),
            capture_output=True,
            text=True,
            timeout=300,  # Increased from 60 to 300 seconds (5 minutes)
            env=env,
            check=False,
        )
        if result.returncode != 0:
            logger.error(
                "Error applying migrations:\n%s",
                result.stderr.strip() or result.stdout.strip() or "unknown error",
            )
            return
        logger.info("Database migrations applied successfully (conversations, fsm_storage)")
    except subprocess.TimeoutExpired:
        logger.warning("Migration timeout exceeded (>300s)")
    except Exception as e:
        logger.warning("Failed to apply database migrations: %s", e)
