"""
config.py - Shared logger setup for YOLO benchmark suite.
"""

import logging
from pathlib import Path


def setup_logger(log_path: str) -> None:
    """
    Configure root logger to write to *log_path*.

    Creates any missing parent directories automatically.
    Calling this more than once in the same process is safe
    (handlers are cleared first).
    """
    path = Path(log_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    # Remove stale handlers so re-entrant calls don't duplicate output.
    root = logging.getLogger()
    root.handlers.clear()

    logging.basicConfig(
        filename=str(path),
        level=logging.INFO,
        format="%(asctime)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def log_system_info(model: str, fmt: str) -> None:
    """Write a session header block to the active log."""
    sep = "=" * 35
    logging.info(sep)
    logging.info(f"MODEL  : {model}")
    logging.info(f"FORMAT : {fmt}")
    logging.info(sep)