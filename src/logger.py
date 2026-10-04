import logging
import sys
from typing import Any

import structlog
from litestar.logging.config import StructLoggingConfig

HANDLERS_FOR_MUTE = ("uvicorn", "uvicorn.error", "uvicorn.access", "litestar")


def get_shared_processors() -> list[Any]:
    return [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]


def setup_logging(level: int = logging.INFO) -> None:
    shared = get_shared_processors()
    structlog.configure(
        processors=shared + [structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.JSONRenderer(),
        ],
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)

    # uvicorn/litestar вешают свои хендлеры — перенаправляем их в root (JSON)
    for name in HANDLERS_FOR_MUTE:
        lg = logging.getLogger(name)
        lg.handlers.clear()
        lg.propagate = True


def get_litestar_logging_config() -> StructLoggingConfig:
    return StructLoggingConfig(
        processors=get_shared_processors()
        + [structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        log_exceptions="always",
    )
