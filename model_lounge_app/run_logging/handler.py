"""Run-scoped logging handler with batched Postgres persistence."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from logging import LogRecord

from model_lounge_app.database.connection import get_db_session
from model_lounge_app.database.models.run_log_line import RunLogLine
from model_lounge_app.run_logging.context import run_id_var, step_id_var
from model_lounge_app.settings import get_settings


@dataclass(frozen=True)
class BufferedLogLine:
    created_at: datetime
    level: str
    logger: str
    step_id: str | None
    message: str


def _level_name(levelno: int) -> str:
    return logging.getLevelName(levelno)


class RunLogHandler(logging.Handler):
    """Capture log records for a single run and flush them to Postgres in batches."""

    def __init__(self, run_id: str) -> None:
        super().__init__()
        self.run_id = run_id
        settings = get_settings()
        self._min_level = getattr(logging, settings.RUN_LOG_MIN_LEVEL.upper(), logging.INFO)
        self._buffer: list[BufferedLogLine] = []
        self._lock = threading.Lock()

    def emit(self, record: LogRecord) -> None:
        if record.levelno < self._min_level:
            return
        try:
            message = self.format(record)
            line = BufferedLogLine(
                created_at=datetime.fromtimestamp(record.created, tz=UTC),
                level=_level_name(record.levelno),
                logger=record.name,
                step_id=step_id_var.get(),
                message=message,
            )
            with self._lock:
                self._buffer.append(line)
        except Exception:
            self.handleError(record)

    def drain_buffer(self) -> list[BufferedLogLine]:
        with self._lock:
            lines = self._buffer[:]
            self._buffer.clear()
        return lines

    def flush_to_db(self) -> int:
        lines = self.drain_buffer()
        if not lines:
            return 0
        run_id = run_id_var.get() or self.run_id
        with get_db_session() as db:
            for line in lines:
                db.add(
                    RunLogLine(
                        run_id=run_id,
                        created_at=line.created_at,
                        level=line.level,
                        logger=line.logger,
                        step_id=line.step_id,
                        message=line.message,
                    )
                )
            db.commit()
        return len(lines)
