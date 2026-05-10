import json
import logging
import sys
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import IO

_correlation_id: ContextVar[str] = ContextVar("correlation_id", default="")

def set_correlation_id(value: str) -> None:
    _correlation_id.set(value)

def get_correlation_id() -> str:
    return _correlation_id.get()

class _JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        corr = get_correlation_id()
        return json.dumps({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": corr if corr else None,
        })

def configure_logging(level: str = "INFO", stream: IO = sys.stdout) -> None:
    handler = logging.StreamHandler(stream)
    handler.setFormatter(_JSONFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)

def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
