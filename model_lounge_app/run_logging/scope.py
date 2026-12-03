"""Install and tear down per-run logging handlers."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, contextmanager

from model_lounge_app.run_logging.context import run_id_var, step_id_var
from model_lounge_app.run_logging.handler import RunLogHandler
from model_lounge_app.settings import get_settings

_ML_LOGGER_NAME = "model_lounge_app"


async def _periodic_flush(handler: RunLogHandler, interval: float) -> None:
    while True:
        await asyncio.sleep(interval)
        handler.flush_to_db()


@asynccontextmanager
async def run_log_scope(run_id: str) -> AsyncIterator[RunLogHandler]:
    """Attach a run log handler for the duration of experiment execution."""
    settings = get_settings()
    min_level = getattr(logging, settings.RUN_LOG_MIN_LEVEL.upper(), logging.INFO)
    handler = RunLogHandler(run_id)
    handler.setLevel(min_level)
    handler.setFormatter(logging.Formatter("%(message)s"))
    ml_logger = logging.getLogger(_ML_LOGGER_NAME)
    previous_level = ml_logger.level
    ml_logger.setLevel(min_level)
    ml_logger.addHandler(handler)

    run_token = run_id_var.set(run_id)
    flush_task = asyncio.create_task(_periodic_flush(handler, settings.RUN_LOG_FLUSH_INTERVAL_SECONDS))
    try:
        yield handler
    finally:
        flush_task.cancel()
        try:
            await flush_task
        except asyncio.CancelledError:
            pass
        handler.flush_to_db()
        ml_logger.removeHandler(handler)
        ml_logger.setLevel(previous_level)
        run_id_var.reset(run_token)


@contextmanager
def step_log_scope(step_id: str):
    """Set step attribution for log lines emitted during step execution."""
    token = step_id_var.set(step_id)
    try:
        yield
    finally:
        step_id_var.reset(token)
