"""Structured lifecycle log lines for experiment runs."""

from __future__ import annotations

import logging

_logger = logging.getLogger("model_lounge_app.run_logging.lifecycle")


def log_run_started(experiment_name: str) -> None:
    _logger.info("Run started for experiment %s", experiment_name)


def log_run_finished(status: str) -> None:
    _logger.info("Run finished with status %s", status)


def log_step_started(step_id: str, step_type: str) -> None:
    _logger.info("Step %s (%s) started", step_id, step_type)


def log_step_finished(step_id: str, duration_ms: int, status: str) -> None:
    _logger.info("Step %s finished with status %s in %dms", step_id, status, duration_ms)


def log_step_retry(step_id: str, attempt: int, max_attempts: int, error: str, delay_seconds: float) -> None:
    _logger.warning(
        "Step %s attempt %d/%d failed: %s. Retrying in %.1fs...",
        step_id,
        attempt,
        max_attempts,
        error,
        delay_seconds,
    )
