"""统一日志配置：控制台 + 滚动文件 + 请求关联 ID + Access 日志。

仅使用标准库与 Starlette（FastAPI 已依赖），不额外引入 loguru 等包。
所有日志（应用 / Uvicorn / SQLAlchemy）共用同一套格式与 handler，
便于服务器上按 request_id 串联一次请求的完整链路。
"""
from __future__ import annotations

import contextvars
import logging
import logging.config
import re
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings, get_settings

APP_LOGGER = "app"
ACCESS_LOGGER = "app.access"
MANAGED_LOGGERS = (
    "",
    APP_LOGGER,
    ACCESS_LOGGER,
    "uvicorn",
    "uvicorn.error",
    "uvicorn.access",
    "sqlalchemy.engine",
    "pymysql",
)

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "hellonote_request_id", default="-"
)


class RequestIdFilter(logging.Filter):
    """注入请求关联 ID，并为未显式声明 event 的日志补默认值。"""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        if not hasattr(record, "event"):
            record.event = "-"
        return True


def set_request_id(value: str) -> contextvars.Token[str]:
    return request_id_var.set(value)


def reset_request_id(token: contextvars.Token[str]) -> None:
    request_id_var.reset(token)


def get_logger(name: str | None = None) -> logging.Logger:
    return logging.getLogger(name or APP_LOGGER)


def _resolve_level(raw: str) -> int:
    level = getattr(logging, str(raw).upper(), None)
    return level if isinstance(level, int) else logging.INFO


def _resolve_log_path(settings: Settings) -> Path:
    raw = Path(settings.log_file)
    return raw if raw.is_absolute() else Path(settings.log_dir) / raw


def configure_logging(settings: Settings | None = None) -> None:
    """初始化日志系统；可由模块导入与 lifespan 各调用一次，重复调用不会叠加 handler。"""
    cfg = settings or get_settings()
    level = _resolve_level(cfg.log_level)
    level_name = logging.getLevelName(level)
    handlers: dict[str, dict[str, Any]] = {}

    if cfg.log_to_console:
        handlers["console"] = {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "level": level_name,
            "formatter": "standard",
            "filters": ["request_id"],
        }

    if cfg.log_to_file:
        log_path = _resolve_log_path(cfg)
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            # 提前探测可写性：权限不足时退回控制台，不让日志配置拖垮应用启动。
            with log_path.open("a", encoding="utf-8"):
                pass
        except OSError as exc:  # noqa: BLE001 - 日志降级不能阻断服务
            print(f"[logging] 文件日志不可用，已退回控制台：{exc}", file=sys.stderr)
        else:
            handlers["file"] = {
                "class": "logging.handlers.RotatingFileHandler",
                "filename": str(log_path),
                "maxBytes": cfg.log_max_bytes,
                "backupCount": cfg.log_backup_count,
                "encoding": "utf-8",
                "level": level_name,
                "formatter": "standard",
                "filters": ["request_id"],
            }

    # 两个开关都关闭时保留控制台，避免静默丢失所有日志。
    if not handlers:
        handlers["console"] = {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "level": level_name,
            "formatter": "standard",
            "filters": ["request_id"],
        }

    # 先清掉 Uvicorn 已安装的默认 handler，避免控制台重复输出。
    for name in MANAGED_LOGGERS:
        logger = logging.getLogger(name)
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()

    handler_names = list(handlers)
    config: dict[str, Any] = {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {
            "request_id": {"()": "app.core.log_config.RequestIdFilter"},
        },
        "formatters": {
            "standard": {
                "format": (
                    "[%(levelname)s]%(asctime)s - %(name)s - "
                    "%(event)s - %(message)s"
                ),
                "datefmt": "%Y-%m-%d %H:%M:%S",
            },
        },
        "handlers": handlers,
        "root": {"handlers": handler_names, "level": level_name},
        "loggers": {
            APP_LOGGER: {"handlers": handler_names, "level": level_name, "propagate": False},
            ACCESS_LOGGER: {
                "handlers": handler_names,
                "level": "INFO" if cfg.log_access else "WARNING",
                "propagate": False,
            },
            "uvicorn": {"handlers": handler_names, "level": level_name, "propagate": False},
            "uvicorn.error": {
                "handlers": handler_names,
                "level": level_name,
                "propagate": False,
            },
            # Access 由 RequestLoggingMiddleware 统一输出，关闭 Uvicorn 自带版本以免重复。
            "uvicorn.access": {
                "handlers": handler_names,
                "level": "WARNING",
                "propagate": False,
            },
            # 生产环境默认不记录 SQL 语句，避免日志爆炸与敏感数据泄露。
            "sqlalchemy.engine": {
                "handlers": handler_names,
                "level": "WARNING",
                "propagate": False,
            },
            "pymysql": {"handlers": handler_names, "level": "WARNING", "propagate": False},
        },
    }
    logging.config.dictConfig(config)


def _normalize_request_id(value: str | None) -> str:
    if not value:
        return ""
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "", value).strip("._-")
    return cleaned[:64]


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()[:64]
    if request.client:
        return request.client.host
    return "-"


class RequestLoggingMiddleware:
    """为每个 HTTP 请求分配关联 ID，并记录方法、路径、状态与耗时。"""

    def __init__(self, app: ASGIApp, *, enabled: bool = True) -> None:
        self.app = app
        self.enabled = enabled
        self.logger = logging.getLogger(ACCESS_LOGGER)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self.enabled:
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        request_id = _normalize_request_id(request.headers.get("x-request-id"))
        request_id = request_id or uuid.uuid4().hex
        token = set_request_id(request_id)
        started = time.perf_counter()
        status_code = 500

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            elapsed_ms = (time.perf_counter() - started) * 1000
            self.logger.info(
                "req=%s method=%s path=%s status=%s duration=%.1fms client=%s",
                request_id,
                request.method,
                request.url.path,
                status_code,
                elapsed_ms,
                _client_ip(request),
                extra={"event": "http_access"},
            )
            reset_request_id(token)
