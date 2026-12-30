"""Configures logging once at startup from LOG_LEVEL."""

from __future__ import annotations

import logging

_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
_REPORT_LOGGER = "execution_memory.report"


def configure_logging(level: str) -> None:
    logging.basicConfig(level=level, format=_FORMAT)
    # Run reports are the CLI's output, so they print plainly at INFO whatever the level.
    report = logging.getLogger(_REPORT_LOGGER)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    report.addHandler(handler)
    report.setLevel(logging.INFO)
    report.propagate = False
    for noisy in ("httpx", "urllib3", "databricks.sdk", "mlflow"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def report_logger() -> logging.Logger:
    return logging.getLogger(_REPORT_LOGGER)
