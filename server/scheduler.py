"""Background runner that checks enabled strategies every minute.

The scheduler is started from the FastAPI lifespan, never at import time.
Previously ``main.py`` started it on import, so ``python main.py`` with
``reload=True`` (the module is imported by the reloader and by the worker) or
several workers ran several schedulers and could place duplicate orders.

Guards:
    * ``ENABLE_SCHEDULER=0`` disables it (e.g. for an API-only instance);
    * one scheduler per process;
    * on PostgreSQL a session-level advisory lock allows one scheduler across
      all processes and replicas; it is released when the process ends.
"""

from __future__ import annotations

import os
import threading
from typing import Any

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import text

ADVISORY_LOCK_KEY = 0x415453  # "ATS"
_FALSE_VALUES = {"0", "false", "no", "off"}

_state_lock = threading.Lock()
_scheduler: BackgroundScheduler | None = None
_lock_connection: Any = None


def scheduler_enabled() -> bool:
    return os.getenv("ENABLE_SCHEDULER", "1").strip().lower() not in _FALSE_VALUES


def start_strategy_scheduler(engine: Any) -> bool:
    """Start the scheduler if allowed; return whether this call started it."""
    global _scheduler, _lock_connection
    with _state_lock:
        if _scheduler is not None:
            return False
        if not scheduler_enabled():
            print("Strategy scheduler disabled (ENABLE_SCHEDULER)")
            return False

        acquired, connection = _acquire_singleton_lock(engine)
        if not acquired:
            print("Strategy scheduler already runs in another process, not starting")
            return False

        scheduler = BackgroundScheduler()
        scheduler.add_job(
            func=_run_enabled_strategies,
            trigger=IntervalTrigger(minutes=1),
            id="strategy_runner",
            name="Run enabled strategies every minute",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        scheduler.start()
        _scheduler, _lock_connection = scheduler, connection
        print("Strategy scheduler started (interval: 1 min)")
        return True


def stop_strategy_scheduler() -> None:
    global _scheduler, _lock_connection
    with _state_lock:
        if _scheduler is not None:
            _scheduler.shutdown(wait=False)
            _scheduler = None
        if _lock_connection is not None:
            _lock_connection.close()  # releases the advisory lock
            _lock_connection = None


def _run_enabled_strategies() -> None:
    # Imported lazily: the trading services pull in TensorFlow and broker clients.
    from services.automation_service import check_and_run_strategies

    check_and_run_strategies()


def _acquire_singleton_lock(engine: Any) -> tuple[bool, Any]:
    """Return ``(acquired, connection)``; the connection holds the lock while open."""
    if engine.dialect.name != "postgresql":
        return True, None  # no cross-process guard available (e.g. SQLite)

    # AUTOCOMMIT: the session-level lock must not keep a transaction open for hours.
    connection = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
    acquired = connection.execute(
        text("SELECT pg_try_advisory_lock(:key)"), {"key": ADVISORY_LOCK_KEY}
    ).scalar()
    if not acquired:
        connection.close()
        return False, None
    return True, connection
